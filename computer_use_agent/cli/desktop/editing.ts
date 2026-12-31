// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// Focus and an unsent draft say nothing about whether the user is still typing.
// Keep an active IME composition intact even while its candidate list is idle.
export class EditActivity {
  private timer?: NodeJS.Timeout;
  private composing = false;
  constructor(private onIdle: () => void) {}

  get active() {
    return this.composing || this.timer !== undefined;
  }

  update(composing: boolean) {
    this.reset();
    this.composing = composing;
    if (!composing) {
      this.timer = setTimeout(() => {
        this.timer = undefined;
        this.onIdle();
      }, 900);
    }
  }

  reset() {
    clearTimeout(this.timer);
    this.timer = undefined;
    this.composing = false;
  }
}

// On macOS a blurred panel can still own the active application. Return
// keyboard ownership before the host samples AX, then show without activation.
export function yieldPanel(win: Pick<import("electron").BrowserWindow, "blur" | "showInactive">,
                           app: Pick<import("electron").App, "hide">) {
  win.blur();
  app.hide();
  win.showInactive();
}
