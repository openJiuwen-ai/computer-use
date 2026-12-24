# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import pytest

from computer_use_agent.realtime.context import delivered_readback, excerpt


def _crowded_tree(*rows):
    toolbar = [f"{i} text field Label {i}, Actions: AXShowMenu" for i in range(260)]
    return "\n".join(["Window 0, Example", "Tree: full", *toolbar, *rows, *toolbar])


def test_table_target_keeps_related_values_and_action_in_source_order():
    rows = [
        "Region: 300 row",
        "\t301 text Value: 西部数据中心",
        "\t302 text Value: 7",
        "\t303 button 查看, Actions: AXPress",
    ]
    source = _crowded_tree(*rows)
    content = excerpt(source, "查看西部数据中心", visual=True)
    assert "\n".join(rows) in content
    assert set(delivered_readback([source], content)).issuperset(row.strip() for row in rows)


def test_mail_selection_keeps_parent_and_label_without_repeating_the_branch():
    rows = [
        "280 container (clickable) Actions: AXPress, AXShowMenu",
        "\t281 container Actions: AXShowMenu",
        "\t\t282 text Value: 归档",
    ]
    content = excerpt(_crowded_tree("278 text Value: 09:41", *rows), "查看邮件", visual=True)
    assert "278 text Value: 09:41" in content
    assert "\n".join(rows) in content
    assert content.count("280 container") == 1


@pytest.mark.parametrize("visual,limit", [(True, 3600), (False, 8000)])
def test_settings_state_and_short_number_survive_long_links(visual, limit):
    link = "270 link URL: https://example.test/" + "x" * 2000 + " | 271 checkbox, Selected: true, Actions: AXPress"
    source = _crowded_tree(link, "272 text Value: 2.5")
    content = excerpt(source, visual=visual)
    assert len(content) <= limit
    assert "271 checkbox, Selected: true, Actions: AXPress" in content
    assert "272 text Value: 2.5" in content
    assert "x" * 80 not in content
    assert link not in set(delivered_readback([source], content))


def test_explicit_budget_keeps_the_matching_group_and_error():
    target = "300 text Value: 会议室占用率"
    source = _crowded_tree(target, "Error: failed to refresh")
    content = excerpt(source, "会议室占用率", visual=True, budget=320)
    assert len(content) <= 320
    assert target in content and "Error: failed to refresh" in content


def test_unnamed_region_and_grouped_measurement_survive_repeated_values():
    rows = [
        "Region [left]: 300 container (clickable) @A",
        "\t301 container Actions: AXShowMenu",
        "\t\t302 text Value: 调整阈值",
        "303 container (clickable) Actions: AXPress",
        "\t304 text Value: ℃ | 305 text Value: 21.6",
    ]
    values = [f"{i} button Sensor {i}, Value: {i}, Actions: AXPress" for i in range(500, 750)]
    counters = [
        f"{i} container (clickable) Actions: AXPress\n\t{i + 1} container\n\t\t{i + 2} text Value: 设备信息"
        for i in range(800, 950, 3)
    ]
    definition = '280 button 应用, @A=Actions: "AXPress"'
    content = excerpt(_crowded_tree(definition, *values, *counters, *rows), visual=True)
    assert "\n".join(rows) in content
    assert definition in content


def test_ocr_labels_keep_window_and_selector_legend_when_ax_is_dense():
    header = "Visual elements (window=8, source=macOSVision, marked on the image):"
    how = "app.element(VisualRef(n), window=8)  # n is the number after v"
    warning = 'app.element("label", window=8) tries AX first. A new read on this App invalidates old visual elements.'
    legend = [header, "from computer_use import VisualRef", how, warning]
    blocks = [f"{i} container" for i in range(1200)]
    source = _crowded_tree(*blocks, *legend, 'v1 "上一步"', 'v2 "查看详情"', *blocks)
    result = excerpt(source, visual=True, budget=1800)
    assert "\n".join(legend) in result
    assert 'v2 "查看详情"' in result


def test_short_actionable_choice_survives_repeated_long_goal_matches():
    records = [f"{i} text Value: 西部机房业务服务资源利用率 {i}" for i in range(300, 450)]
    control = "501 container (clickable) 已归档/全部, Actions: AXPress, AXShowMenu"
    navigation = [f"{i} container (clickable) 导航, Actions: AXPress" for i in range(600, 710)]
    text = _crowded_tree(*navigation, *records, control)
    content = excerpt(text, "查看西部机房业务服务资源利用率，筛选已归档", visual=True, budget=1800)
    assert control in content
    assert "西部机房业务服务资源利用率" in content
    assert len(content) <= 1800
