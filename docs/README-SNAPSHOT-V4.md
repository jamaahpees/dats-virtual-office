# DATS Exterior Office · V4

One virtual office on the original exterior DATS court. Camera presets move around the same scene. There are no separate rooms, character galleries, or monster employee models.

## Current implementation

- Ten stable desk slots and stylized human staff, inspired by the supplied DATS uniform references: navy/white jackets, colored trousers, boots, hair and Digivice belt devices. Agent names remain operational Soul codenames.
- Existing exterior architecture, gates, hover vehicles, benches, cargo, holograms and mascot retained. Cyberpunk workstations have dual screens, drawers, keyboards, mouse, chair, cup and digital devices. Shared furniture includes briefing table, globe, server, recharge bar, archive, schedule console, approval terminal, lockers and DigiEgg display.
- Click humans/desks for profile, skills and chat. Click connected objects to open the appropriate office workflow. The keyboard-accessible object directory offers the same actions without WebGL.
- Human walking routes avoid office furniture. Work animates typing; briefing moves participants to the central table. Idle staff can drink/read and return after 24 seconds; active work cancels visual leisure. Movement never completes tasks.
- Up to four projected speech balloons, prioritized by selection and current events, show Soul catchphrases, task state, approvals, briefing turns or the latest rule-based chat response. A toggle hides them.
- A 10-second gathering window and 8-second briefing turns give participants time to assemble and the reader time to read. The simulation clock also governs meeting progression.

## Shared office engine

`dist/office-core.js` preserves the imported agent Soul data and safeguards, typed skill validation, task dependencies, run records, one-use time-limited human approvals, schedules in WITA, meeting minutes, artifacts and event history. Existing browser state remains under `dats-office-v2`; changing presentation does not erase user tasks.

Serve `dist` with any static HTTP server. No build is needed. Three.js 0.128.0 and OrbitControls are vendored. Run `node tests/office-core.test.cjs`, `node tests/ceo-coordinator.test.cjs`, and `node tests/exterior-office.test.cjs` for engine and geometry/route checks.

All operations are local dummy simulation: no LLM, live agent runtime, shell, market orders, social publication, or multiuser authorization. Schedules run only while the tab is active and opted in. Browser WebGL rendering is not visually verified in the managed implementation environment.

Original model uploads are untouched. Removed character assets are absent from the published bundle. Original source licenses remain with their authors. This is a fan-themed workspace.

## Command center update

CEO now occupies the central axis of the second-floor exterior terrace, with an extended command desk, floating television and holographic side panels. Other workstations also have floating displays. The CEO television reflects live dummy counts from the shared snapshot. Gathering uses ten numbered, spaced positions facing the central briefing table; the Gather team button starts a recorded Soul Core briefing for active, non-suspended staff.

The base palette uses navy/graphite structure, slate paving, teal glass and restrained amber/cyan accents. Human uniforms retain lighter contrast. The quality menu is available inside the shared viewport and remembers the choice in this browser:

| Quality | Pixel ratio cap | Frame cap | Shadows | Ambient effects |
| --- | ---: | ---: | --- | --- |
| Low | 0.75 | 30 fps | Off | Minimal |
| Mid | 1.25 | 45 fps | 1024 px | On |
| High | 2 | 60 fps | 2048 px, soft | On |

Actual render size follows the viewport and device pixel ratio; frame caps are not a performance guarantee. Staff, task state and interactions are retained at all quality levels. Run `node tests/render-quality.test.cjs` for profile application checks. Scene tests also verify center placement, all ten gathering destinations and separation.


## Second-floor CEO and statue promenade

The CEO desk, chair, floating TV, avatar home and focus camera are located at the center of the existing upper terrace (floor surface y=4.8). A 26-tread route on the right main stair connects this desk to the ground gathering center and recharge area, including interrupted trips and the return upstairs. No separate room is introduced.

Eight original procedural chibi sculptures follow the uploaded collection image: Agumon, Biyomon, Tentomon, Gabumon, Gatomon, Patamon, Gomamon and Palmon. Four evenly spaced pedestals on each side of the upper railing face the office. Each has a nameplate, luminous rim and a close-up camera action. They are modeled geometry inspired by the reference, not imported or reconstructed production meshes. The source image is not used as a billboard or as an employee avatar.

Checks cover statue bounds and separation, clear central access, CEO floor elevation, staircase path, gathering and return, plus existing engine, quality and UI workflows. Browser GPU visual review remains unavailable.

## Full viewport and CEO coordination

Base fills the viewport below a simple top bar: Base, Tim, Pekerjaan. CEO chat is the primary action; team and CEO panels open on demand and can be closed. Camera and quality controls float above the scene. Browser fullscreen includes the app navigation and panels. Mobile retains the top navigation and a CEO launcher.

The CEO accepts supported Indonesian request intents and creates a reviewable, deterministic plan, selecting active staff from their allowed skills. Delegation validates the entire plan and submits it atomically through the same task engine. News → digest → content dependencies, VPS diagnosis before repair, and human approval gates remain intact. Unsupported or incomplete requests produce clarification; no LLM or unrestricted instruction execution is claimed. Staff can still be contacted or assigned work directly.

Completed or blocked tasks generate sourced staff reports. One visitor at a time walks upstairs to the CEO report pad, presents a tablet, submits the report into CEO conversation and returns to the desk. Actual visual arrival callbacks advance report phases; a bounded engine fallback delivers through the data link when WebGL is unavailable. Work completion remains owned by the task engine. Meetings wait for current work/presentation, gather in spaced positions, take turns using actual task results and store minutes in the CEO panel.

The audit and final menu decisions are in `docs/REVIEW-STRUKTUR-MENU.md`. State remains under `dats-office-v2`, with additive requests/reports fields. Existing local tasks and Soul settings are preserved. Engine, renderer settings, geometry/routing and DOM workflows have been checked; browser GPU visual review is unavailable in the managed environment.
