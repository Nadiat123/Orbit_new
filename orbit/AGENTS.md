# ORBIT project instructions

Read [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) for the current prototype setup and data flow.

- Inspect the relevant source before making changes. Keep each change minimal and scoped to the requested fix. Avoid unrelated refactors or restructuring.
- Preserve the working browser and handheld workflows, existing data, and API contracts. Check the affected flow through its normal entry point after a fix.
- Preserve the existing ESP32-C5, ILI9488, and XPT2046 wiring. Before editing `firmware/main.py`, make a separate backup of the currently working firmware. Preserve the existing `firmware/main_WORKING_RF.py` snapshot.
- Keep the November 26, 2026 submission prototype on MicroPython. Defer any Arduino or native promiscuous-mode migration until explicitly requested.
- Keep RF readings grounded in actual device observations. Leave unavailable noise and SNR fields absent, label derived SNR as estimated, and keep demo data clearly identified.
- Keep Wi-Fi credentials, device tokens, and other secrets out of documentation, examples, and replies.
- Keep updates and final responses concise. State which checks ran and flag any hardware behavior that could not be verified.

The initial task is documentation only. Wait for separately requested fixes before editing application or firmware code.
