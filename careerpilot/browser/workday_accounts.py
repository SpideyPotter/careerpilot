"""Fill Workday's known account controls using a private, per-employer vault."""
from urllib.parse import urlsplit

from playwright.async_api import TimeoutError as BrowserTimeout

from careerpilot.employer_credentials import claim_credentials, generated_password, has_credentials, save
from careerpilot.store import Conflict


def workday_control(page, automation_id):
    return page.locator(f'[data-automation-id="{automation_id}"]:visible')


async def sign_in(store, owner, state, *, create=False):
    page = state['page']
    origin = state['origin']

    def validate_destination():
        url = urlsplit(page.url)
        if f'{url.scheme}://{url.netloc}' != origin or '/apply/' not in url.path:
            raise Conflict('Employer credentials can only be used on this Workday application sign-in page')

    validate_destination()
    if create and has_credentials(store, owner, origin):
        raise Conflict('Credentials already exist for this employer. Use saved sign-in instead.')
    if not create and not has_credentials(store, owner, origin):
        raise Conflict('No saved credentials for this employer')

    try:
        email_entry = workday_control(page, 'SignInWithEmailButton')
        if await email_entry.count() == 1:
            await email_entry.click(timeout=3500)
        if create:
            entry = workday_control(page, 'createAccountLink')
            if await entry.count() == 1:
                await entry.click(timeout=3500)
            submit = workday_control(page, 'createAccountSubmitButton')
        else:
            entry = workday_control(page, 'signInLink')
            if await entry.count() == 1:
                await entry.click(timeout=3500)
            submit = workday_control(page, 'signInSubmitButton')
        email_field = workday_control(page, 'email')
        password_field = workday_control(page, 'password')
        verify_field = workday_control(page, 'verifyPassword')
        await submit.wait_for(timeout=8000)
        validate_destination()
        required = [email_field, password_field, submit, *([verify_field] if create else [])]
        for control in required:
            if await control.count() != 1:
                raise Conflict('Workday controls are ambiguous. Use the interactive sign-in.')
        if not create and await verify_field.count():
            raise Conflict('Workday is showing registration. Use the interactive sign-in.')
        if create:
            profile = store.get_kind(state['run_id'], 'profile')
            if not profile:
                raise Conflict('Save and verify your profile before creating an employer account')
            save(store, owner, origin, profile[0]['email'], generated_password())
        values = claim_credentials(store, owner, origin)
        if not values:
            raise Conflict('A sign-in was attempted recently. Use the interactive page to check the result.')
        email, password = values
        try:
            validate_destination()
            await email_field.fill(email)
            validate_destination()
            await password_field.fill(password)
            if create:
                await verify_field.fill(password)
            validate_destination()
            # Workday covers its submit button with a transparent click_filter
            # element; a person's click lands on that overlay, so click it too.
            overlay = page.locator('form [data-automation-id="click_filter"]:visible')
            if await overlay.count() == 1:
                await overlay.click()
            else:
                await submit.click()
            # Workday can leave the login form mounted while its request is still running.
            try:
                outcome = await page.wait_for_function(
                    r"""() => {
                       const visible = el => !!el?.getClientRects().length;
                       const password = document.querySelector('[data-automation-id="password"]');
                       const next = document.querySelector('[data-automation-id="bottom-navigation-next-button"]');
                       if (visible(next) && !visible(password)) return 'signed_in';
                       const message = document.body.innerText;
                       if (/incorrect (?:email|password)|invalid (?:email address or password|credentials)|email address or password is incorrect|unable to sign in|email or password is incorrect/i.test(message)) return 'rejected';
                       if (/account (?:is )?already exists|email address already in use/i.test(message)) return 'existing_account';
                       if (/check your (?:email|inbox)|verify your email|verification code|multi-factor authentication/i.test(message)) return 'verification';
                       if (/account (?:is )?locked|too many attempts/i.test(message)) return 'locked';
                       return null;
                    }""",
                    timeout=16000,
                )
                return await outcome.json_value()
            except BrowserTimeout:
                return 'unconfirmed'
        except Exception:
            # Browser errors can include locator parameters or page content.
            raise Conflict('Workday did not confirm the account action. Check the employer screen.') from None
    except BrowserTimeout:
        raise Conflict('Workday did not show the expected account form. Use the interactive page.') from None


ACCOUNT_STATUS = {
    'rejected': 'Workday rejected the saved email or password. Check or replace the saved sign-in.',
    'existing_account': 'Workday says an account already exists. Use that account or its password reset.',
    'verification': 'Workday asks for verification. Complete it in the employer window.',
    'locked': 'Workday temporarily locked sign-in. Check the employer window for recovery options.',
    'unconfirmed': 'CareerPilot sent the sign-in request, but Workday did not open the application. Check its sign-in screen.',
}
