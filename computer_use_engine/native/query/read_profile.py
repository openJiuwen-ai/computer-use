# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Provider field names and capability negotiation for native observation."""

from computer_use.native.queries import reading_foreground_tree, reading_write_result
from computer_use.native.semantics import (
    FIELDS,
    RAW_NODE_METADATA_FIELDS,
    TABLE_FIELDS,
    WINDOWS_OBSERVATION_SCOPE_FIELDS,
    WINDOWS_ON_DEMAND_FIELDS,
    WINDOWS_READ_V2_FIELDS,
    WINDOWS_TEXT_CONTEXT_FIELDS,
    WINDOWS_TEXT_LINE_FIELDS,
    followed_relations,
)

MACOS_MENU_SHORTCUT_FIELDS = (
    "AXMenuItemCmdChar",
    "AXMenuItemCmdModifiers",
    "AXMenuItemCmdVirtualKey",
    "AXMenuItemCmdGlyph",
)

# Keep the observed identity, geometry, window boundary and control state.
# Embedded objects, line layout, virtualized items and cross-tree discovery
# belong to the full read, not every frame of a foreground window.
_UIA_FOREGROUND_FIELDS = (
    "ControlType", "Name", "LocalizedControlType", "AutomationId", "HelpText",
    "NativeWindowHandle", "BoundingRectangle", "IsOffscreen", "IsEnabled", "HasKeyboardFocus",
    "IsKeyboardFocusable", "IsPassword", "SelectionItem.IsSelected", "Toggle.ToggleState",
    "ExpandCollapse.ExpandCollapseState", "Window.IsModal", "Value.Value", "Value.IsReadOnly",
    "RangeValue.Value", "RangeValue.Minimum", "RangeValue.Maximum",
    "GridItem.Row", "GridItem.Column", "AccessKey", "AcceleratorKey",
    "Text.DocumentRange", "Text.Selection", "Text.CaretRange",
    "UIA.ReferenceScope", "UIA.ReferenceScopeEvidence", "Win32.WindowContentScope",
)


# Element text pages retain the binding and captured text. Skip only known
# presentation fields. Identity (including row/column ranges), selection,
# container writability and newly added provider evidence must survive.
_AX_TEXT_PAGE_OMISSIONS = frozenset((
    "AXRoleDescription", "AXTitle", "AXDescription", "AXHelp", "AXSelected", "AXExpanded", "AXModal",
    "AXElementBusy", "AXHasPopup", "AXPlaceholderValue", "AXDisclosing", "AXDisclosureLevel", "AXOrientation",
    "AXRowCount", "AXColumnCount", "AXIndex", "settable.AXFocused", "AXPosition", "AXSize", "AXMinValue",
    "AXMaxValue", "AXValueIncrement", "AXValueDescription", *MACOS_MENU_SHORTCUT_FIELDS,
))


def _uia_fields(fields, features, options):
    omitted = set(WINDOWS_ON_DEMAND_FIELDS)
    for capability, keys in (
        ("nativeUiaReadV2", WINDOWS_READ_V2_FIELDS),
        ("nativeObservationScopes", WINDOWS_OBSERVATION_SCOPE_FIELDS),
        ("nativeUiaTextLines", WINDOWS_TEXT_LINE_FIELDS),
        ("nativeUiaTextContext", WINDOWS_TEXT_CONTEXT_FIELDS),
        ("nativeWindowReadiness", ("Win32.ClientRectangle",)),
        ("nativeWindowContent", ("Win32.WindowContentScope",)),
    ):
        if capability not in features:
            omitted.update(keys)
    if "nativeUiaTextLines" in features and "Text.LineRanges" in fields:
        options["primary_fields"] = ["Text.LineRanges"]
    if "nativeUiaTextContext" in features and "Text.CaretRange" in fields:
        options["focused_fields"] = ["Text.CaretRange"]
    return [name for name in fields if name not in omitted]


def _ax_fields(fields, request, features, options):
    if reading_write_result.get():
        # A provider can change focus or dismiss newly shown controls when a
        # selection-range getter runs during the automatic result read.
        fields = [field for field in fields if field != "AXSelectedTextRange"]
    supports_focused_window = request.scope_kind == "window" and "nativeFocusedReadV1" in features
    if supports_focused_window and request.children_page is None and (request.relation_page is None):
        options["focused_element"] = True
    if "nativeActuators" not in features:
        actuators = {"editable", "readOnly", "focusWritable", "valueWritable", "textWritable"}
        fields = [name for name in fields if FIELDS["macos"].get(name) not in actuators]
    return [*fields, "AXDocument"]


def _foreground_window_query(request, platform, features):
    if not reading_foreground_tree.get() or request.scope_kind != "window":
        return False
    if request.children_page is not None or request.relation_page is not None or request.text_page:
        return False
    if platform == "windows":
        return "nativeForegroundUiaV1" in features
    return platform == "macos" and {
        "nativeForegroundTreeV1", "nativeFocusedReadV1", "nativeQueryActionProfile",
    } <= set(features)


def read_fields(request, platform, features, options):
    """Select native fields without spending the common observation budget."""
    strict_native_window = (
        platform == "windows" and "nativeStrictWindowRead" in features and request.scope_kind == "window"
    )
    if request.strict_window or strict_native_window:
        options["strict_window"] = True
    if request.fields is not None:
        # A narrow companion tree participates in the same name lookup as
        # the window it accompanies. The ordinary (non-viewport) AX matcher
        # needs the provider's content edges even on empty controls.
        if platform == "macos" and reading_foreground_tree.get() and request.scope_kind == "window":
            contents = followed_relations(platform, features, content_only=True)
            if contents:
                options["follow_relations"] = list(contents)
        return request.fields

    if _foreground_window_query(request, platform, features):
        if platform == "windows":
            options["visible_only"] = True
            return _uia_fields(_UIA_FOREGROUND_FIELDS, features, options)
        options.update(visible_only=True, focused_element=True, action_detail="none")
        return [
            "AXRole", "AXSubrole", "AXTitle", "AXDescription", "AXValue", "AXIdentifier", "AXURL", "AXDocument",
            "AXPosition", "AXSize", "AXEnabled", "AXSelected", "AXExpanded", "AXFocused", "AXPlaceholderValue",
            "AXHelp", "AXValueDescription", "AXRowIndexRange", "AXColumnIndexRange", "AXModal", "AXDisclosing",
            "AXMinValue", "AXMaxValue",
        ]

    relations = () if request.scope_kind == "applicationContent" else followed_relations(platform, features)
    if relations:
        options["follow_relations"] = list(relations)
    semantics = FIELDS[platform]
    fields = [key for key, meaning in semantics.items() if meaning != "hasPopup"]
    if platform == "windows":
        fields = _uia_fields(fields, features, options)
    elif platform == "macos":
        fields = _ax_fields(fields, request, features, options)
    elif platform == "linux" and "nativeTableFacts" not in features:
        fields = [name for name in fields if name != "visible"]

    advertised = set(features)
    if {"nativeBusyFacts", "nativeAdvertisedFields"} <= advertised:
        options["advertised_fields"] = [key for key in fields if semantics.get(key) == "busy"]
    else:
        fields = [key for key in fields if semantics.get(key) != "busy"]
    if "nativeScroll" not in features:
        fields = [key for key in fields if semantics.get(key) != "orientation"]
    if {"nativeTableFacts", "nativeAdvertisedFields"} <= advertised:
        table = [key for key in fields if semantics.get(key) in TABLE_FIELDS]
        if table:
            options.setdefault("advertised_fields", []).extend(table)
    else:
        fields = [key for key in fields if semantics.get(key) not in TABLE_FIELDS]

    if platform == "macos":
        if "nativeAdvertisedFields" in features:
            extra = [*MACOS_MENU_SHORTCUT_FIELDS, "AXHasPopup"] if "nativeMenuShortcuts" in features else ["AXHasPopup"]
            fields.extend(extra)
            options.setdefault("advertised_fields", []).extend(extra)
        if "nativeParameterizedText" in features:
            options["text_content"] = True
    if "nativeRawNodeMetadata" in features:
        fields.extend(RAW_NODE_METADATA_FIELDS[platform])
    single_text_page = platform == "macos" and request.text_page and request.max_nodes == 1
    text_only = single_text_page and request.children_page is None and request.relation_page is None
    if text_only and {"nativeQueryActionProfile", "nativeParameterizedText"} <= advertised:
        fields = [key for key in fields if key not in _AX_TEXT_PAGE_OMISSIONS]
        remaining = [key for key in options.pop("advertised_fields", ()) if key in fields]
        if remaining:
            options["advertised_fields"] = remaining
        options["action_detail"] = "none"
    return fields
