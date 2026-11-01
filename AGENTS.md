# Working preferences

- Ask the user for missing credentials, provider/model choices, and required
  configuration when they are needed to complete or verify requested work.
  Do not assume these choices or stop at reporting that credentials are missing.
- Request secret configuration through the local environment or a secret manager;
  do not ask the user to paste API keys into chat, and never print or commit secrets.
- Verify execution before claiming it works. Clearly distinguish fixture tests,
  model execution, and end-to-end protocol verification.
