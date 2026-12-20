# Tasks: Captura de Clips de Partidas

**Input**: Design documents from `specs/001-football-clip-capture/`

**Prerequisites**: `spec.md`, `plan.md`

**Organization**: Tasks are ordered by dependency and grouped by implementation concern and user story. `[P]` indicates work that can proceed in parallel after its stated prerequisites.

## Phase 1: Setup

**Purpose**: Establish safe configuration and repository boundaries.

- [x] T001 Document the required camera, clip-duration, buffer-limit, output-directory, and naming-toggle environment variables in `README.md` without committing credential values.
- [x] T002 [P] Add runtime dependency and executable prerequisites for FFmpeg/OpenCV/Pillow/Tkinter to `README.md` and verify `requirements.txt` uses the project’s intended encoding and package declarations.
- [x] T003 [P] Add an ignore rule for `.env`, buffer directories, and generated clips in `.gitignore`, preserving any existing repository-specific rules.

## Phase 2: Foundational Infrastructure

**Purpose**: Build shared configuration, process lifecycle, file naming, and error reporting before user stories.

- [x] T004 Implement typed environment loading and validation in `main.py`, including camera sources, clip duration X, maximum buffer size, directories, and the naming feature toggle; reject missing, non-numeric, or invalid values with explicit messages.
- [x] T005 Remove camera URLs and credentials hardcoded in `main.py` and make the existing environment configuration the single source for both camera connections.
- [x] T006 Define shared camera/clip status and error reporting in `main.py` so UI code can distinguish processing, completed, partial, unavailable-source, FFmpeg, and storage failures.
- [x] T007 [P] Create deterministic, collision-resistant output-name helpers in `main.py` for empty prefix, normalized prefix, timestamp, and mandatory `CAM1`/`CAM2` suffixes.
- [x] T008 [P] Create filesystem helpers in `main.py` for directory creation, safe temporary files, atomic completion markers/renames, and cleanup of stale temporary files.
- [x] T009 Define controlled FFmpeg process startup and shutdown in `main.py`, including per-camera process handles, stderr capture/logging, and cleanup on normal exit and failure.

**Checkpoint**: Configuration, file safety, process lifecycle, and error states are available to all user stories.

## Phase 3: User Story 1 - Capturar o lance nas duas câmeras (Priority: P1) - MVP

**Goal**: Maintain two disk-backed FFmpeg buffers and assemble a synchronized retroactive clip pair when ENTER is confirmed.

**Independent Test**: With two test feeds or recorded RTSP sources, observe 1-second segments in both buffers, rotate past the configured limit, press ENTER, and obtain one chronological clip per camera without overwriting existing clips.

- [x] T010 [US1] Implement one FFmpeg segmenter per camera in `main.py`, writing nominal 1-second segments to `clips_buffer_cam1/` and `clips_buffer_cam2/` with names that sort chronologically.
- [x] T011 [US1] Implement finalization detection in `main.py` so the active/incomplete segment is excluded from rotation and clip assembly until it is complete.
- [x] T012 [US1] Implement independent circular-buffer rotation in `main.py`, deleting the oldest finalized segments when each camera reaches its configured limit and never exceeding that limit.
- [x] T013 [US1] Implement chronological segment selection in `main.py` using a shared capture instant and the configured X-second duration, including the insufficient-history case.
- [x] T014 [US1] Implement FFmpeg concat-list creation and per-camera clip assembly in `main.py`, preserving segment order and cleaning temporary concat lists after success or failure.
- [x] T015 [US1] Make clip assembly independent per camera in `main.py`, reporting partial success and ensuring failed output files are not added to the clip history.
- [x] T016 [US1] Update `ui.py` so ENTER triggers one capture operation for both cameras, rejects overlapping capture requests, and displays processing/success/partial-failure messages without blocking the Tkinter event loop.
- [x] T017 [US1] Implement startup and shutdown wiring in `ui.py`/`main.py` so both segmenters start before capture is enabled and stop cleanly when the window closes or the process receives a termination signal.
- [x] T018 [US1] Implement the two live camera panels in `ui.py`, showing CAM1 and CAM2 stacked in the right approximately 80% area with independent unavailable-feed status.

**Checkpoint**: The P1 workflow works end-to-end with two cameras, disk buffers, rotation, ENTER capture, and explicit failures.

## Phase 4: User Story 2 - Nomear o lance capturado (Priority: P2)

**Goal**: Support automatic timestamp naming or optional prefix naming behind a feature toggle.

**Independent Test**: Run once with naming disabled and once enabled; confirm empty-prefix and non-empty-prefix names contain timestamp plus the correct camera suffix.

- [x] T019 [US2] Implement the naming feature-toggle read from environment/configuration in `main.py` and expose its current state to `ui.py`.
- [x] T020 [US2] Implement the prefix popup and ENTER confirmation flow in `ui.py`, showing it only when naming is enabled and keeping keyboard focus in the text field.
- [x] T021 [US2] Apply prefix normalization and filename safety validation in `main.py`, covering whitespace-only, reserved characters, path separators, and excessive length.
- [x] T022 [US2] Integrate the generated prefix/timestamp/CAM suffix names into the shared assembly flow without changing the synchronized segment selection.
- [x] T023 [US2] Add UI feedback for canceled/empty/invalid naming input and ensure automatic timestamp-only saving remains available when the toggle is disabled.

**Checkpoint**: Naming behavior is independently switchable and preserves the P1 capture path.

## Phase 5: User Story 3 - Consultar clips anteriores (Priority: P3)

**Goal**: Show existing and newly completed clips by filename only.

**Independent Test**: Start with existing final clips and buffer segments, open the application, and confirm only final clip filenames appear; save another pair and confirm both names appear without restart.

- [x] T024 [US3] Update clip discovery in `main.py` to scan configured final-clip directories recursively or consistently across CAM1/CAM2 while excluding buffer segments and temporary files.
- [x] T025 [US3] Update `ui.py` to load the history at startup, show an explicit empty state, and refresh only after successful final-file completion.
- [x] T026 [US3] Ensure restart behavior preserves existing final clips and never clears final output directories while initializing or clearing camera buffers.

**Checkpoint**: The operator can verify prior and newly saved clips without playback functionality.

## Phase 6: Validation and Polish

**Purpose**: Validate the complete feature against the specification and harden operational behavior.

- [x] T027 [P] Add focused unit tests for environment validation, filename generation, prefix normalization, segment ordering, and buffer-limit rotation in `tests/`.
- [x] T028 [P] Add integration/fixture tests for concat-list assembly, missing-history handling, partial camera failure, and exclusion of incomplete segments in `tests/`.
- [ ] T029 Run a manual 60-minute two-camera soak test and confirm buffer limits, feed visibility, process cleanup, and no UI lockups; record the procedure in `README.md`.
- [x] T030 Verify all generated names contain timestamp plus `CAM1`/`CAM2`, no completed clip is overwritten, and only successful outputs enter the history.
- [x] T031 Review logging and error messages in `main.py`/`ui.py` for actionable FFmpeg, source, concat, environment, and storage failures.
- [x] T032 Run the project’s available checks and update `requirements.txt` or documentation only for issues discovered during validation.

## Dependencies and Execution Order

### Phase Dependencies

- **Phase 1** has no prerequisites.
- **Phase 2** depends on Phase 1 and blocks all user stories.
- **Phase 3 (US1)** depends on Phase 2 and is the MVP.
- **Phase 4 (US2)** depends on T007 and the completed assembly flow from Phase 3.
- **Phase 5 (US3)** depends on the final-output conventions from Phase 3 and can proceed after T014.
- **Phase 6** depends on the implemented stories; T027 and T028 can run in parallel with documentation/soak preparation.

### Parallel Opportunities

- T002, T003, T007, and T008 can run in parallel after setup inspection.
- T010 and T018 can be developed in parallel after T009, provided both use the shared camera configuration/status model.
- T019 and T021 can be developed in parallel after T007.
- T024 and T025 can be developed in parallel after T014.
- T027 and T028 can run in parallel once the corresponding helpers and assembly contracts are stable.

## Implementation Strategy

1. Complete configuration and process/file safety foundations.
2. Deliver US1 as the MVP: disk buffers, rotation, synchronized selection, FFmpeg concatenation, and two live feeds.
3. Add the optional naming flow without changing capture timing or buffer behavior.
4. Add persistent history listing and restart-safe discovery.
5. Run focused automated checks plus a real two-camera soak test.
