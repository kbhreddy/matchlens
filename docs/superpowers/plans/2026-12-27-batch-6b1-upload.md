# Seamless video upload and broadcast validation

**Goal** — Select a local recording, confirm the verified match and rights, then
prepare a silent preview and start analysis in one operation. Keep the existing
demo and manual analysis available. Scope follows the approved 6B.1 design in
[the roadmap](../../../ROADMAP.md). Tactical export remains separate.

**Architecture** — Next.js streams a bounded file to the loopback FastAPI job.
An isolated PyAV worker scales the image and checks every presentation time.
The optional analysis step reuses the existing vision worker and private lifetime.
Preserve Liquid Glass, V2, uncertainty and gaps. Keep user media out of Git.

- [x] Decoder specialist. Write failing tests in tests/test_video_worker.py
  for a large screen recording, borders, and limits. Update api/video_worker.py
  for 1 GiB, 4096 × 3072 pixels, conservative border removal and bounded
  output. Verify with unittest discovery restricted to test_video_worker.py.
- [x] Web specialist. Test file selection and observation coverage in web/tests,
  then implement upload progress, one-step analysis and coverage in
  web/app/footage. Verify with npm test and npm run typecheck.
- [x] Lead. Test the proxy and API for limits, consent, fixture provenance,
  automatic analysis, cancellation and cleanup. Update api/fixtures.py,
  api/footage.py and the Next footage route. Verify with test_footage.py
  and web/tests/footage.mjs.
- [x] Lead. Verify real footage locally with permission and verified fixture.
  Compare sampled predictions with human labels. Record limitations and use
  generated material for portable checks. Run browser tests at five widths.
- [x] Lead. Collect Claude review of scoped code, address findings, run full
  verification and privacy checks, update the handoff and interview guide,
  commit locally, save Handshake, capture screenshots and open on Mac.
