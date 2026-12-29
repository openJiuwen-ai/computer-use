# Windows dispatch review matrix

The signatures below enumerate the public operations in `computer_use_engine/__init__.pyi`. Test names are relative to `tests/regression`, with `test_` and `.py` omitted. Each row describes independent mechanisms for one binding. The driver must keep the addressed and global scopes distinct.

| Signature | Original target | Mechanisms to evaluate | Stages | Related tests |
| --- | --- | --- | --- | --- |
| Computer.document(topic) | SDK | local reference | read | compatibility/public_sync_sdk |
| Computer.close() | session | release held pairs, finish and retire | cleanup | windows_worker_input |
| Computer.list_apps() | desktop | live application inventory | discover | windows_application_directory |
| Computer.list_windows(app_name) | application selector | HWND catalogue, retained identities | discover | windows_application_directory |
| Computer.wait_for_window(app_name,title,timeout_ms) | application selector | poll the window catalogue for a title match or title list change until the deadline | discover observe | ../unit_tests/wait_for_window |
| Computer.show_window(window) | retained session window | requires nativeGlobalInput:showWindow, unavailable on Windows | bind prepare | ../unit_tests/global_window_click |
| Computer.app(selector,app_class) | index or application | live instance, launch and bind | discover bind | windows_query_root |
| Computer.app(window_title,app_class) | title | matching live windows and their application | discover bind | compat_windows_title_scope |
| Computer.read(view,full,visual) | desktop | roots, captured desktop and optional visual index | read | windows_query_root |
| Computer.watch(region,fps) | desktop or screen region | native frame stream and shared ring | bind prepare read | ../unit_tests/frame_stream |
| Frame.screen_point(x,y) | captured frame pixel | apply frame origin and scale | read | ../unit_tests/frame_stream |
| Frame.metadata() | retained frame | read capture timing, identity and pixel mapping from the frame | read | ../unit_tests/shared_frames |
| Frame.render(spec) | retained frame | encode retained pixels under output bounds | read | ../unit_tests/frame_output |
| FrameStream.checkpoint() | active capture stream | native monotonic confirmation requires a V2 driver | observe | ../unit_tests/shared_frames |
| FrameStream.latest(timeout,confirmed_after) | active capture stream | read latest committed slot, reject unsupported confirmation on V1 | read | ../unit_tests/frame_stream |
| FrameStream.wait_changed(after,timeout) | retained frame cursor | compare ring generation and sequence | observe | ../unit_tests/shared_frames |
| FrameStream.close() | retained stream and ring | stop native capture and release ring | cleanup | ../unit_tests/frame_stream |
| Computer.point(at) | desktop image | delivered pixel transform | bind | global_input_foundation |
| Computer.click(options,at,target) | screen, image, explicit object | system point, prepared retained window and point | bind prepare send cleanup | global_input_foundation |
| Computer.scroll(direction,at,target,pages) | screen, image, explicit object | resolved point and global wheel | bind send cleanup | global_input_foundation |
| Computer.drag(start,end) | two screen or retained endpoints | system button, moves and release | bind send cleanup | global_input_foundation |
| Computer.gesture(start) | touch device | touchGesture capability required, no desktop input | prepare | ../unit_tests/mobile_motion |
| Computer.begin_drag(start,timeout) | screen or retained endpoint | held global button | bind send cleanup | held_drag |
| Computer.type_text(text) | global focus | system character events | send cleanup | global_input_foundation |
| Computer.press_key(key) | global focus | system key events, borrowed modifiers | send cleanup | global_input_foundation |
| Computer.paste(text) | global focus | publish, system chord, conditional restore | prepare send cleanup | global_input_foundation |
| App.from_app(app) | application object | same binding | bind | compatibility/public_sync_sdk |
| App.point(at,window) | delivered window image | exact tile, offset, scale | bind | windows_visual_fallback |
| App.close_window(window) | original top-level window | WindowPattern.Close, WM_CLOSE | bind send observe | close_window |
| App.reopen() | original application | current visible instance, restore, launch | bind prepare send observe | windows_reopen |
| App.element(target,timeout_ms,window,fresh) | instance, optional window | reference, lookup path, visual ref | discover bind | windows_query_root |
| App.read(view,full,menu_path,allow_foreground,window,visual) | instance, optional window | tree, window capture, menu, visual | bind read | windows_visual_fallback |
| App.watch(window,region,fps,require_exact) | application or observed window region | bind capture source and start frame stream, reject unsupported exact mode on V1 | bind prepare read | ../unit_tests/frame_stream |
| App.click(options,at,window,force_pointer,observe) | retained window tile | equivalent action, client or frame button sequence, optional observation | bind prepare send observe cleanup | ../unit_tests/app_click_observation |
| App.scroll(direction,at,pages,window) | original viewport point | ScrollPattern, addressed wheel | bind prepare send cleanup | windows_bound_dispatch |
| App.drag(start,end,window) | two points on original window | directed drag sequence | bind prepare send cleanup | windows_bound_dispatch |
| App.gesture(start) | app on touch device | touchGesture capability required, no desktop input | prepare | ../unit_tests/mobile_motion |
| App.begin_drag(start,window,timeout) | point on original window | held directed button | bind prepare send cleanup | app_held_drag |
| App.type_text(text,window) | window recipient | edit, directed characters | bind prepare send cleanup | windows_bound_dispatch |
| App.paste(text,window) | window recipient | WM_PASTE, directed chord, restore | bind prepare send cleanup | windows_dispatch_guarantee |
| App.press_key(key,window,at) | window recipient | directed key pair and modifiers, positioned keys require native support | bind prepare send cleanup | windows_bound_dispatch |
| Target.at(point) | delivered image | retain capture and change the image point | bind | compatibility/mcp_image_delivery_coordinates |
| Target.preview() | retained image point | local preview of the captured pixels | read | compatibility/mcp_image_delivery_coordinates |
| TouchGesture.finger(index) | touch-only plan | select a contact timeline | prepare | ../unit_tests/mobile_motion |
| TouchGesture.down(target) | touch-only plan | append initial contact at the target | bind prepare | ../unit_tests/mobile_motion |
| TouchGesture.move_to(target,duration) | touch-only plan | append contact movement | bind prepare | ../unit_tests/mobile_motion |
| TouchGesture.hold(duration) | touch-only plan | extend contact duration | prepare | ../unit_tests/mobile_motion |
| TouchGesture.up() | touch-only plan | append contact release | prepare | ../unit_tests/mobile_motion |
| TouchGesture.perform() | touch-only plan | submit to the touch backend, no Windows mouse fallback | send cleanup | ../unit_tests/mobile_motion |
| DragGesture.move_to(target) | retained gesture | scope-specific move | bind send | app_held_drag |
| DragGesture.move_and_observe(target,app,window) | retained gesture and observation | move, independent read | bind send observe | held_drag |
| DragGesture.status() | retained gesture | original owner state | read | app_held_drag |
| DragGesture.release() | retained gesture | matching release or already ended | send cleanup | app_held_drag |
| Element.target() | retained element | object reference | bind | windows_query_root |
| Element.read(cursor,until_text,timeout_ms) | retained element | node, page and bounded text wait | bind read | element_observe_until |
| Element.state_in(observation) | retained element | lookup in supplied capture | bind read | captured_element_state |
| Element.read_text(cursor,length) | retained element | text ranges and pagination | bind read | windows_query_root |
| Element.click(options,observe) | retained element | equivalent object, directed point, optional observation | bind prepare send observe cleanup | ../unit_tests/app_click_observation |
| Element.activate(observe,pointer_first) | retained element | same click route without native activation support, preserve addressed or global scope | bind prepare send observe cleanup | ../unit_tests/foreground_input |
| Element.scroll(direction,pages) | retained viewport | ScrollPattern, addressed wheel | bind prepare send cleanup | windows_bound_dispatch |
| Element.select_text(text,expected_value,observe) | retained editor | requires nativeTextSelectionV1, unsupported on Windows with no keyboard fallback | bind prepare | ../unit_tests/text_selection |
| Element.type_text(text,replace) | retained editor | selection insertion, whole value, directed editor keyboard | bind prepare send cleanup | windows_replacement_candidates |
| Element.paste(text) | retained editor | addressed paste and chord | bind prepare send cleanup | windows_bound_dispatch |
| Element.press_key(key) | retained control | addressed key sequence | bind prepare send cleanup | windows_bound_dispatch |
| Element.focus() | retained control | directed focus | bind prepare send observe | windows_dispatch_guarantee |
| Element.open_menu() | original expander | equivalent menu actions | bind send observe | windows_dispatch_guarantee |
| Element.perform_action(action) | retained control | exact named native action | bind send observe | windows_bound_dispatch |
| VisualElement.ref() | delivered index | retained ID | bind | windows_visual_fallback |
| VisualElement.label() | delivered index | retained text | read | windows_visual_fallback |
| VisualElement.rect() | delivered index | retained geometry | read | windows_visual_fallback |
| VisualElement.confidence() | delivered index | detector confidence | read | windows_visual_fallback |
| VisualElement.target() | retained visual evidence | tile and geometry | bind | windows_visual_fallback |
| VisualElement.click(options) | retained visual evidence | original image point | bind prepare send cleanup | windows_visual_fallback |
| VisualElement.scroll(direction,pages) | retained visual evidence | original viewport point | bind prepare send cleanup | windows_visual_fallback |
| VisualElement.read_text(length) | delivered visual evidence | label slice | read | visual_read_query_binding |
| VisualElementInfo.center() | delivered visual evidence | center point | bind | windows_visual_fallback |
| VisualIndex.element(ref) | delivered visual index | exact reference | bind | visual_read_query_binding |
| Observation.read_details(element,cursor,length) | delivered observation | page or retained detail | bind read | windows_query_root |
| Observation.screenshot_metadata() | delivered observation | read the attached screenshot facts and pixel mapping when available | read | ../unit_tests/screenshot_metadata |
