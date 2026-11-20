const form = document.querySelector('#account-form');
const password = document.querySelector('#password');
const submit = document.querySelector('#account-submit');
const toggle = document.querySelector('#switch-mode');
const error = document.querySelector('#account-error');
let registering = false;

toggle.addEventListener('click', () => {
  registering = !registering;
  document.querySelector('#account-title').textContent = registering ? 'Create an account' : 'Sign in';
  document.querySelector('#account-description').textContent = registering
    ? 'Set up your private CareerPilot workspace.'
    : 'Access your saved profile and applications.';
  document.querySelector('#switch-text').textContent = registering ? 'Already have an account?' : 'New to CareerPilot?';
  toggle.textContent = registering ? 'Sign in' : 'Create an account';
  submit.firstChild.textContent = registering ? 'Create account ' : 'Sign in ';
  password.autocomplete = registering ? 'new-password' : 'current-password';
  password.minLength = registering ? 12 : 1;
  document.querySelector('#password-hint').hidden = !registering;
  error.hidden = true;
  document.querySelector('#email').focus();
});

async function sendCredentials(path, credentials) {
  const response = await fetch(path, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(credentials),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(typeof data.detail === 'string' ? data.detail : 'Could not complete your request. Try again.');
  }
}

form.addEventListener('submit', async event => {
  event.preventDefault();
  error.hidden = true;
  submit.disabled = true;
  toggle.disabled = true;
  const credentials = {email: document.querySelector('#email').value, password: password.value};
  try {
    if (registering) await sendCredentials('/api/accounts', credentials);
    await sendCredentials('/api/session', credentials);
    sessionStorage.removeItem('cp_run');
    sessionStorage.removeItem('cp_browser');
    location.assign('/workspace');
  } catch (failure) {
    error.textContent = failure.message;
    error.hidden = false;
  } finally {
    submit.disabled = false;
    toggle.disabled = false;
  }
});

async function showRecentListings() {
  try {
    const response = await fetch('/api/offers?compact=true');
    if (!response.ok) return;
    const {offers} = await response.json();
    const recent = offers.filter(offer => offer.status === 'active').slice(0, 2);
    if (!recent.length) return;
    const list = document.querySelector('#recent-listings');
    for (const {payload: job} of recent) {
      const row = document.createElement('li');
      const title = document.createElement('strong');
      const company = document.createElement('small');
      title.textContent = job.title;
      company.textContent = [job.company, job.location].filter(Boolean).join(' · ');
      row.append(title, company);
      list.append(row);
    }
    document.querySelector('#listing-preview').hidden = false;
  } catch {
    // Public browsing remains available when the preview request fails.
  }
}
showRecentListings();
