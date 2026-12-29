# Read-only display prototype

This directory is an isolated development fixture, not a released feature.
The Web candidate also has an optional read-only disclosure in the actual
conversation renderer, reusing the canonical JS source. The existing text,
Markdown, task cards, message protocol and persistence remain unchanged.
The Android candidate also uses the shared Kotlin parser and a local read-only
disclosure after the original message. Its static design preview remains debug-only.

## Version 1 data

The canonical Python validator lives in `backend/app/core/readonly_display.py`; the fixture entry delegates to it. The original plain text and the optional JSON string are separate inputs. An optional sidecar helper is disabled by default; it is not called by the current message path.
The Web candidate accepts only an explicitly supplied typed `readonly_display`
object on a canonical, non-transient ordinary assistant row with message IDs
and original content. It adds a separate optional disclosure; it never replaces
the original body used to read, select, copy and reply. The private view value is
not serialized into history writes. Current server code does not emit this field;
server-side capability negotiation, producer, persistence/replay, live stream
and physical device verification are separate work. Android keeps existing strict
idle-history and replacement protocol classification unchanged; a row with this
new field is not classified as a legacy plain history. Do not enable server emission
until that compatibility boundary is explicitly addressed and tested. A missing, unsupported or invalid display
leaves the entire original plain text alone. The supported shapes are:

- `{"version":1,"type":"Text","text":"中文"}`
- `{"version":1,"type":"List","items":["第一项","第二项"]}`
- `{"version":1,"type":"Table","columns":["名称","数量"],"rows":[["薄荷","三片"]]}`

The input limit is 8,192 UTF-16 code units, including whitespace. Text is
limited to 2,048 units; list items and table headers/cells to 256 units each.
A list has 1–20 items; a table has 1–6 columns and 1–20 rows, with equal row
widths. Blank strings, unsupported versions/types and extra fields are not
displayed as structured content. Strings are displayed literally. The
prototype has no actions, active links, forms, executable markup, network
requests, or model invocation.

`contract.json` is a small synthetic shared corpus with four accepted shapes
and eight full-original fallback cases. All three implementations can read
the same examples. It is not an exhaustive protocol proof.

## Run the existing checks

From the repository root, with the project's normal Python and Node environments:

```sh
python3 -B -m unittest discover -s tools/readonly-display -v
node --test tools/readonly-display/display.test.js
python tools/readonly-display/browser_check.py
python -m pytest backend/tests/test_readonly_display_contract.py -q
```

The preview and Node entry both use `backend/app/web/static/readonly-display.js`.
The browser check requires actual Chromium and WebKit; missing browsers fail.
Web QA also exercises the actual chat renderer with synthetic canonical rows.

The pytest entry invokes the two host-side suites and reports a failure if
a required test file or Node is missing, or a suite returns nonzero.
It is included by the existing full backend pytest discovery.

From `android-native/`, with the project's existing Android SDK, JDK and
Gradle dependencies:

```sh
gradle --offline :app:testDebugUnitTest --tests '*ReadonlyDisplay*Test'
```

If the runtime dependencies are not cached, the Gradle task cannot be
claimed to pass. Independent JVM and compile checks are separate evidence.
The Android preview is a developer-only static fixture, not real-device
validation. The candidate's canonical message projection tests are distinct
from real Android rendering, accessibility, compatibility, and release acceptance.
