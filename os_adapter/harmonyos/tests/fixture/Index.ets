// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import { common } from '@kit.AbilityKit';
import { window } from '@kit.ArkUI';

@Entry
@Component
struct Index {
  @StorageLink('screenshots') screenshots: number = 0;
  @State first: string = 'Alpha';
  @State second: string = 'Beta';
  @State redirect: string = '';
  @State saves: number = 0;
  @State swap: boolean = false;
  @State shifted: boolean = false;
  @State result: string = 'Waiting';
  @State motion: string = 'No motion';
  @State query: string = '';
  @State listMode: boolean = false;
  @State dialMode: boolean = false;
  @State minute: number = 9;
  private initial: Date = new Date(2026, 0, 1, 16, 9);
  @State trace: string = 'Trace';
  private touchStart: number = 0;
  private firstX: number = 0;
  private firstY: number = 0;
  private active: number = 0;
  private contacts: number = 0;
  private gap: number = 0;
  private lastUp: number = 0;
  private peak: number = 0;
  private movedX: boolean = false;
  private turn: boolean = false;

  private traceEvent(event: TouchEvent): void {
    if (event.type === TouchType.Down) {
      if (this.active === 0) {
        this.touchStart = Date.now();
        this.contacts += 1;
        this.gap = this.lastUp ? this.touchStart - this.lastUp : 0;
        this.firstX = event.changedTouches[0].x;
        this.firstY = event.changedTouches[0].y;
        this.peak = 0;
        this.movedX = false;
        this.turn = false;
      }
      this.active += 1;
      this.peak = Math.max(this.peak, this.active);
    } else if (event.type === TouchType.Move) {
      if (this.movedX && Math.abs(event.changedTouches[0].y - this.firstY) > 12) {
        this.turn = true;
      }
      if (event.changedTouches[0].x - this.firstX > 24) {
        this.movedX = true;
      }
    } else if (event.type === TouchType.Up || event.type === TouchType.Cancel) {
      this.active = event.type === TouchType.Up ? Math.max(this.active - 1, 0) : 0;
      this.lastUp = Date.now();
      this.trace = 'Touches ' + this.peak + ' Active ' + this.active + ' Turn ' + (this.turn ? 'yes' : 'no') +
        ' Contact ' + (this.lastUp - this.touchStart) + ' Groups ' + this.contacts + ' Gap ' + this.gap;
    }
  }

  private scroller: Scroller = new Scroller();

  private context(): common.UIAbilityContext {
    return this.getUIContext().getHostContext() as common.UIAbilityContext;
  }

  build() {
    Column() {
      if (this.dialMode) {
        Text('Minute ' + this.minute).height(80)
        TimePicker({ selected: this.initial })
          .width(312).height(200).useMilitaryTime(true).loop(true).id('dial')
          .onChange((value: TimePickerResult) => { this.minute = value.minute; })
      } else if (this.listMode) {
        Text('Picked ' + this.result)
        Row() {
          Button('Edge').width(130).height(50).translate({ x: -60 })
            .onClick(() => { this.result = 'edge'; })
          Button('Shift').onClick(() => {
            this.scroller.scrollTo({ xOffset: 0, yOffset: 36, animation: false });
          })
          Button('Wheel').onClick(() => { this.dialMode = true; })
        }.width('100%')
        List({ scroller: this.scroller, space: 3 }) {
          ForEach([1, 2, 3, 4, 5, 6, 7, 8, 9], (n: number) => {
            ListItem() {
              Button('Row ' + n).width('84%').height(65).onClick(() => { this.result = 'item ' + n; })
            }
          })
        }.width('100%').height(480)
        Button('Below').width('100%').height(60).onClick(() => { this.result = 'wrong'; })
      } else {
        this.form()
      }
    }.width('100%').height('100%')
  }

  @Builder
  form() {
    Column({ space: 6 }) {
      Text('Agent test form · Shots ' + this.screenshots.toString()).fontSize(22)
      TextInput({ text: this.first, placeholder: 'First' }).id('first')
        .onChange((value: string) => { this.first = value; })
      TextInput({ text: this.second, placeholder: 'Second' }).id('second')
        .onChange((value: string) => { this.second = value; })
      TextInput({ text: this.redirect, placeholder: 'Redirect' }).id('redirect')
        .onChange((value: string) => { this.redirect = value; })
        .onFocus(() => { this.getUIContext().getFocusController().requestFocus('second'); })
      Text('First value ' + this.first).id('firstValue')
      Text('Second value ' + this.second).id('secondValue')
      Row({ space: 4 }) {
        Button('Save').id('save').onClick(() => { this.saves += 1; })
        Button('Replace').onClick(() => { this.swap = !this.swap; })
        Button('Move').onClick(() => { this.shifted = !this.shifted; })
      }
      Text('Saved ' + this.saves.toString()).id('status')
      Row() {
        if (this.shifted) {
          Blank()
        }
        if (this.swap) {
          Button('Same label').onClick(() => { this.result = 'New item'; })
        } else {
          Button('Same label').onClick(() => { this.result = 'Original item'; })
        }
        if (!this.shifted) {
          Blank()
        }
      }.width('100%')
      Text(this.result).id('outcome')
      Text(this.motion).width('100%').height(105).textAlign(TextAlign.Center)
        .backgroundColor('#DDE7F1').id('gestureArea')
        .onTouch((event: TouchEvent) => { this.traceEvent(event); })
        .gesture(GestureGroup(GestureMode.Exclusive,
          PanGesture().onActionEnd((event: GestureEvent) => {
            this.motion = Math.abs(event.offsetY) > Math.abs(event.offsetX) ?
              (event.offsetY > 0 ? 'Downward' : 'Upward') : (event.offsetX > 0 ? 'Rightward' : 'Leftward');
          }),
          TapGesture({ count: 2 }).onAction(() => { this.motion = 'Double tapped'; })
        ))
      Row({ space: 4 }) {
        Button('Bounds').onClick(() => { this.listMode = true; })
        Button('Exit form').onClick(() => {
          this.context().terminateSelf().catch(() => { this.result = 'Exit failed'; });
        })
        Button('Rotate').onClick(() => {
          window.getLastWindow(this.context())
            .then((current: window.Window) => current.setPreferredOrientation(window.Orientation.LANDSCAPE))
            .catch(() => { this.result = 'Rotation failed'; });
        })
      }
      Search({ value: this.query, placeholder: 'Find records' }).id('search')
        .onChange((value: string) => { this.query = value; })
      Text('Query value ' + this.query).id('queryValue')
      Text(this.trace).fontSize(11)
    }.width('100%').height('100%').padding(12)
  }
}
