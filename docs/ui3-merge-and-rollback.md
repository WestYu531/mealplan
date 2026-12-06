# UI 1–3 merged into West

Pre-merge rollback commit: **`47d7a769a1e8107c98b319c9ecb542b379c920ad`**.
This retains the conversational-planning improvements delivered before the UI change.

All three stacked PRs were merged with merge commits, in order, **into West**.
PR #12 and #13 were explicitly retargeted to West after their predecessor merged.
No teammate source branches were deleted, and no main-branch or server deployment
was performed.

| Step | PR / source branch | Merge commit on West |
| --- | --- | --- |
| 1 | #11 `ui/1-navigation-layout` | `6669fd542b946a51ed3a85145e38404c04e77b37` |
| 2 | #12 `ui/2-readable-plans` | `e7e9024dbfb9c6eb38809213d092e33e43b4a379` |
| 3 | #13 `ui/3-banner-welcome` | `ff1795b63db77cdb366f56ea545bedff9b14085e` |

The final merge tree is `f0417d5d18c1ad7f6f100885ee07249e9036484d`, exactly the
tested UI3 source tree at `633a3cb303add7fa6fbe63d34c20b1eafb7be1f9`.

## Included UI

- One top navigation row with Home; Home opens a fresh conversation and retains
  previous saved conversations. Chat and plan have two columns from the first screen.
- Goal pills, chat input for the first message, quieter status text and collapsed
  technical notes.
- Food emojis, owned ingredients first, expandable ingredient chips and a shorter
  How to make it section with source details still available.
- Photo header and welcome card, with Streamlit static serving enabled.

A separate integration follow-up adds `static/` to the app Dockerfile and build
context allowlist. Without it the merged banner would be absent from Docker images.
This is packaging only; no planner/model/nutrition calculation was changed for the merge.

## Verification

- **650 tests passed** on the complete UI3 source, using the existing locked local
  application environment. The teammate-reported path-with-spaces preparation-test
  failure did not occur in this workspace.
- A temporary Streamlit instance served `/app/static/header-banner.jpg` with HTTP
  200 and `image/jpeg`; its 138,803 bytes matched the checked-out image exactly.
  SHA256: `b4f396f8238d15cae32a8b9f6f69269cec96e0a264126e1e807396fac4de7df6`.
- Docker Compose configuration validation passed. A GPU image build/run has not
  been performed; the Docker packaging follow-up does not establish that acceptance.
- Local text/image Git blob hashes were verified against the pinned UI3 tree.
  Original unmodified West files were retained. Data, weights, credentials and
  user sessions were not part of the synchronization or GitHub upload.
- The temporary HTTP server was stopped. Existing local model/web services remain
  stopped. No cloud machines were started and the teammate's endpoint was untouched.

Local evidence: `data/processed/ui3-merge/ui3-original-regression.log` and
`static-acceptance.json`. `latest-backup.txt` points to a source-only archive and
pre-merge Git blob manifest. These generated artifacts remain outside GitHub.

## Rollback

The exact old source remains available at the pre-merge commit above. Inspect it
in a separate checkout or branch so an active deployment's sessions/data remain
untouched. On a shared West branch, use revert commits rather than force-resetting
history: revert the integration follow-up first, then the three merge commits in
reverse order using mainline parent 1. Coordinate the revert with collaborators.

The local `source-before.tar.gz` is an additional source-only fallback. Extract it
into a new directory first; do not overwrite a live application's data or models.

Local source is synchronized; no running webpage was opened for this merge. On a
future authorized deployment, restart Streamlit so the static-serving configuration
takes effect. Existing Docker deployments need a rebuilt app image for the banner.
