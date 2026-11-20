# UX review and fixes — 10 November 2026

Reviewed the running dashboard in Chromium, including desktop and 320, 390 and
768 px viewports. The review used the existing workspace without changing its
profile or source choices. Functional write tests used separate temporary
workspaces and the controlled local employer portal.

## Problems fixed

- The mobile header/navigation occupied about 209 px and two large headings
  pushed jobs below the initial screen. Mobile now uses a compact header, bottom
  navigation and expandable filters. Plain page titles replace repeated slogans.
- Overview showed assessment counts and a setup prompt even for a configured
  profile. It now shows actual pool counts, pending owner questions, application
  queue size, setup status and recently collected jobs.
- Sources required Ctrl/Cmd-click in a native multi-select. They are now labeled
  checkboxes grouped into India search and additional feeds, with a selection count.
  Profile hydration updates its saved-state message and does not overwrite edits.
- Applications mostly exposed the legacy mock draft UI; queue progress was hidden
  on Jobs. The real queue is now in Applications. Demo drafts appear only when
  present and are explicitly labeled as mock submissions.
- Resume uploads could overwrite unsaved visible employer answers. Upload now
  saves and checks those edits before attaching the file. In-memory edits also
  survive stale refresh responses. Unsaved edits prompt before page unload.
- Uploaded resumes showed random filesystem names and duplicate retries could
  conflict. New uploads keep a safe original filename inside a random directory;
  duplicate content within a run reuses its existing document reference.
- Approval required reading raw JSON. Review now shows destination, answers for
  each step, and filenames, with the technical snapshot in a collapsed detail.
- Browser controls now reflect actual form stage and submission settings. Continue
  and Review save typed answers automatically. Edits clear approval; the backend
  still checks the exact payload. Sending remains disabled in the local workspace.
- Reloads forgot the selected tab and active employer session. Non-personal tab
  and opaque session references now restore the workspace; expired sessions give
  a readable message. Unsaved personal answers are not copied into browser storage.
- Notifications displaced the whole page and polling could discard an unfinished
  reply after blur. A compact attention banner opens the questions; in-memory
  replies survive polling. Replies do not grant submission approval.
- Job browsing now supports source filters, clearable empty states, pagination in
  batches of 12, and pause/resume collection. Background refresh avoids rebuilding
  unchanged job cards and application rows.

## Executed verification

- **145 passed, 1 skipped** in the final regression suite.
- Actual Chromium controlled application: answer a notification, force a rejected
  upload, reload/recover the session, attach a resume without retyping name/email/
  country, continue, review readable answers, explicitly approve, submit once,
  and observe the controlled receipt.
- Actual Chromium isolated workspace: correct dashboard counts, source filtering,
  pagination, empty-state recovery, tab persistence, pause collection, mobile
  filters/navigation, real queue presentation, notification draft preservation,
  source checkboxes and preservation of unsaved profile edits during refresh.
- Fixture protocol/browser smoke: PASS across ADK, A2A, CrewAI and both MCP servers,
  plus controlled form upload/approval/receipt. No live employer submission.
- Running updated dashboard: no uncaught browser errors or horizontal overflow at
  widths 1440, 768, 390 and 320. First job starts at about **422 px** on a 390 px
  wide phone viewport. Browser navigation, fields and profile hydration rendered.
- `git diff --check` passes.

Evidence: `data/agent-evaluations/ux-review-20261110/` includes a report and current
screenshots. Earlier screenshots used for comparison are under `/tmp/careerpilot-ux/`.
These checks establish UI behavior and controlled protocol execution; they do not
establish model availability, arbitrary employer form support or recruiting quality.
