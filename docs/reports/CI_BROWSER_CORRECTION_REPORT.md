# CI Browser Correction Report

## Hosted failure and diagnosis

On commit `37f49c2`, [CI #3](https://github.com/YogiSunil/vibetech-fleet/actions/runs/48469720651)
passed backend, frontend, Docker builds, migrations and health checks. Ten
browser tests passed; the final integration test failed in job `148891027070`:
the PDF navigation returned HTTP 200 and `application/pdf`, but
`toHaveURL(printPdfUrl)` timed out with `about:blank`.

The preview's **Open to print** calls `window.open` with the same-origin inline
invoice PDF URL. The separate **Print invoice** action opens a blank popup
synchronously, validates an authenticated PDF fetch and then replaces its
location with that URL. Preview and download also fetch with credentials and
validate the PDF signature. Popup blocking and request failures are reported
in the UI; the preview tells users to download or open the PDF if unavailable.
These actions do not themselves invoke or verify physical printing.

The matching Playwright 1.65.2 Linux headless Chromium shell reproduced the
hosted failure using a disposable Compose database. Further instrumentation
showed that it downloads the inline PDF rather than exposing a native viewer
URL. The popup navigation request and PDF response succeeded; Playwright's
`page.url()` was empty while the URL assertion reported `about:blank`. Windows
Chrome previously navigated the popup to the PDF URL. This is a browser PDF
handling difference, not evidence that the authenticated endpoint failed.

## Correction

The integration test still requires the popup, the exact invoice URL, its
navigation response, HTTP 200, PDF content type and association of the
navigation request with that popup. It independently retrieves the inline PDF
with the authenticated browser context and uses the development-only PDF.js
parser to verify a readable document, the fictional invoice number and the
original company snapshot after the company name changes.

When the Linux headless shell does not expose the viewer URL, the test requires
exactly one download of that URL with the correct filename and parses its
actual bytes with the same invoice and snapshot checks. It records this
viewer limitation as a test annotation. Other browsers must navigate to the
PDF URL without a download. The existing explicit download, financial
reconciliation and employee permission checks remain in the full workflow.
No application behavior, backend code, security settings or migrations changed.

## Verification

- Matching Linux Playwright image, headless shell, isolated fictional Compose
  stack: targeted final integration passed, including the fallback download.
- The full Linux headless browser run passed all 11 tests across eight specs.
  The isolated stack built both images, applied and checked migrations, and
  passed health, readiness, proxy and PDF module checks.
- `python scripts/ci_compose_smoke.py` passed on Windows with installed
  Chrome: both images, migrations, service checks and all 11 browser tests.
  The final integration test passed with the popup at the PDF URL and no
  fallback download; this was headless, not a headed rendering check.
- The test spec was independently type-checked with Node types; the standard
  frontend type-check and lint also passed. Lint reported two existing Fast
  Refresh warnings.
- An initial frontend unit run during concurrent Docker/browser work timed out
  in one test (120 passed). A separate rerun passed all 121 tests; the
  production frontend build also passed.
- The development database, backend and frontend remained healthy; the backend
  health/readiness and frontend health endpoints returned HTTP 200. No
  development business records were used. Backend source was not modified,
  so the backend suite was not rerun; hosted CI #3 had passed it.

The Linux browser container used the built frontend's network namespace and
`http://localhost`, an isolated secure context, so payment idempotency APIs
work as in CI. Earlier reproduction using `http://frontend` reached the PDF
checks but failed later payment actions because that origin was not a secure
context; this was a harness limitation, not a production change. Temporary
Compose resources were cleaned up. The PDF parser emitted optional native
canvas warnings in the Linux container because Windows-installed dependencies
were mounted there, and standard-font warnings in both environments; text
extraction succeeded.

## Limitations and decisions

Native PDF rendering and physical printing are not verified by the Linux
headless fallback. Headed-browser rendering and an actual print operation
require separate verification. The existing preview message provides a
download/open fallback but does not detect whether the native viewer renders.
The parser was added only to test the real generated document instead of
inferring its contents from the PDF signature or response headers. A hosted
pass cannot be claimed until the corrected changes are committed, pushed and
run; no commit or push was made.
