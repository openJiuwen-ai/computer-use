// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import { UIAbility } from '@kit.AbilityKit';
import { window } from '@kit.ArkUI';

export default class FormAbility extends UIAbility {
  onWindowStageCreate(stage: window.WindowStage): void {
    try {
      AppStorage.setOrCreate<number>('screenshots', 0);
      stage.getMainWindowSync().on('screenshot', () => {
        const count: number = AppStorage.get<number>('screenshots') ?? 0;
        AppStorage.set<number>('screenshots', count + 1);
      });
      // The OS can reuse the previous window orientation across a force-stop.
      stage.getMainWindowSync().setPreferredOrientation(window.Orientation.PORTRAIT)
        .then(() => stage.loadContent('pages/Index'))
        .catch(() => { console.error('Cannot open portrait form'); });
    } catch {
      console.error('Form stage is unavailable');
    }
  }
}
