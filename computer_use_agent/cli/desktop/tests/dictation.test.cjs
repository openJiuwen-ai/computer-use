// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { Dictation } = require("../dist/dictation.js");

test("submit complete clauses immediately, preserving cumulative text and only the unsent draft", () => {
  const d = new Dictation();
  assert.equal(d.submitted, false);
  assert.deepEqual(d.advance("打开日历", false), { draft: "打开日历", version: 0 });
  assert.deepEqual(d.advance("打开日历，", false), { event: "update", text: "打开日历，", draft: "", version: 1 });
  assert.equal(d.submitted, true);
  assert.deepEqual(d.advance("打开日历，切到月", false), { draft: "切到月", version: 1 });
  const text = "打开日历, 切到周视图。看明天；";
  assert.deepEqual(d.advance(text + "再", false), { event: "update", text, draft: "再", version: 2 });
  assert.deepEqual(d.advance(text + "再", false), { draft: "再", version: 2 });
  assert.deepEqual(d.advance("打开日历切到周视图，看明天再", false), { draft: "再", version: 2 });
  assert.deepEqual(d.advance(text + "再关闭", true), { event: "final", text: text + "再关闭", draft: "", version: 3 });
});

test("a final confirmation survives punctuation and spacing changes without replay", () => {
  const d = new Dictation();
  assert.deepEqual(d.advance("Go, now!", false), { event: "update", text: "Go, now!", draft: "", version: 1 });
  assert.deepEqual(d.advance("Go now。", false), { draft: "", version: 1 });
  assert.deepEqual(d.advance("Go now.", true), { event: "final", text: "Go now.", draft: "", version: 1 });
  assert.deepEqual(new Dictation().advance("继续", true), { event: "final", text: "继续", draft: "", version: 1 });
});

test("hold once and accept a stable replacement even while the following clause grows", () => {
  const d = new Dictation();
  d.advance("打开通讯录，找到小王，", false);
  assert.deepEqual(d.advance("打开通讯录，找到小张，发", false).event, "hold");
  assert.equal(d.advance("打开通讯录，找到小李，发消", false).event, undefined);
  const text = "打开通讯录，找到小李，发消息。";
  assert.deepEqual(d.advance(text + "内容", false), { event: "update", text, draft: "内容", version: 2 });
  assert.deepEqual(d.advance(text, true), { event: "final", text, draft: "", version: 2 });
});

test("an incomplete correction cannot resubmit the unaffected first clause", () => {
  const d = new Dictation();
  d.advance("打开通讯录，找到小王，", false);
  assert.equal(d.advance("打开通讯录，找到小张", false).event, "hold");
  assert.equal(d.advance("打开通讯录，找到小张", false).event, undefined);
  const text = "打开通讯录，找到小张";
  assert.deepEqual(d.advance(text, true), { event: "final", text, draft: "", version: 2 });
});

test("a transient name rewrite resumes the previous version without replay", () => {
  const d = new Dictation();
  d.advance("找小王，", false);
  assert.equal(d.advance("找小李，", false).event, "hold");
  assert.deepEqual(d.advance("找小王。继续", false), { event: "resume", draft: "继续", version: 1 });
  assert.deepEqual(d.advance("找小王。继续", false), { draft: "继续", version: 1 });
  assert.equal(d.advance("找小李，", false).event, "hold");
  assert.deepEqual(d.advance("找小王，", true), { event: "final", text: "找小王，", draft: "", version: 1 });
});

test("empty or punctuation-only input cannot submit a command and a missing final fails an open submission", () => {
  const d = new Dictation();
  for (const text of [" ", "，！", "…——、；：“”"]) {
    assert.deepEqual(d.advance(text, false), { draft: "", version: 0 });
    assert.deepEqual(new Dictation().advance(text, true), { draft: "", version: 0 });
  }
  d.advance("继续！", false);
  assert.deepEqual(d.advance("  ", true), { event: "failed", draft: "", version: 1 });
});

test("numeric punctuation, domains and query parameters stay inside one clause", () => {
  const d = new Dictation();
  for (const draft of [
    "输入3.",
    "输入3.14和1,",
    "输入3.14和1,000到example.com",
    "打开https://example.com/a?q=1,2",
    "打开example.com/search?q=1",
  ]) {
    assert.deepEqual(d.advance(draft, false), { draft, version: 0 });
  }
  const text = "输入3.14和1,000到example.com；";
  assert.deepEqual(d.advance(text + "下一步", false), { event: "update", text, draft: "下一步", version: 1 });
});

test("a decimal point is meaningful when comparing revisions", () => {
  const d = new Dictation();
  d.advance("输入1.5，", false);
  assert.equal(d.advance("输入15，", false).event, "hold");
  assert.deepEqual(d.advance("输入15。", true), { event: "final", text: "输入15。", draft: "", version: 2 });
});

test("quoted body punctuation stays literal, including when the quote is still open", () => {
  for (const [open, close] of [
    ["“", "”"],
    ['"', '"'],
    ["「", "」"],
  ]) {
    const d = new Dictation();
    const body = "输入" + open + "你好，世界！";
    assert.deepEqual(d.advance(body, false), { draft: body, version: 0 });
    const text = body + close + "，";
    assert.deepEqual(d.advance(text, false), { event: "update", text, draft: "", version: 1 });
    assert.equal(d.advance(text.replace("你好，", "你好。"), true).version, 2);
  }
});

test("an apostrophe inside a word does not end a single-quoted body", () => {
  const draft = "输入'please don't, stop!'";
  assert.deepEqual(new Dictation().advance(draft, false), { draft, version: 0 });
});

test("a longer name sharing a prefix is a second rewrite, not confirmation", () => {
  const d = new Dictation();
  d.advance("找王明，", false);
  assert.equal(d.advance("找李明，", false).event, "hold");
  assert.equal(d.advance("找李明华，", false).event, undefined);
  const text = "找李明华，";
  assert.deepEqual(d.advance(text + "发消息", false), { event: "update", text, draft: "发消息", version: 2 });
});

test("a stable deletion of a previously submitted clause revises the text", () => {
  const d = new Dictation();
  d.advance("打开通讯录，找小王，", false);
  const text = "打开通讯录，";
  assert.equal(d.advance(text, false).event, "hold");
  assert.deepEqual(d.advance(text, false), { event: "update", text, draft: "", version: 2 });
});

test("continuous Mandarin emits stable actions before punctuation, with no app-specific rules", () => {
  const d = new Dictation();
  d.advance("用谷歌浏览器", false);
  assert.deepEqual(d.advance("用谷歌浏览器帮我去", false), {
    event: "update",
    text: "用谷歌浏览器",
    draft: "帮我去",
    version: 1,
  });
  assert.equal(d.advance("用谷歌浏览器帮我去京东", false).event, undefined);
  const two = "用谷歌浏览器帮我去京东上搜索";
  assert.equal(d.advance(two, false).text, "用谷歌浏览器帮我去京东");
  assert.equal(d.advance(two + "出差用的", false).event, undefined);
  assert.equal(d.advance(two + "充电宝", false).event, undefined);
  assert.equal(d.advance(two + "充电宝", true).version, 3);
  const other = new Dictation();
  other.advance("打开星河笔记", false);
  assert.equal(other.advance("打开星河笔记然后新建文档", false).text, "打开星河笔记");
});

test("short pauses submit complete instructions without ending recognition", () => {
  const d = new Dictation();
  d.advance("打开日历", false);
  assert.equal(d.pause(100).event, undefined);
  assert.deepEqual(d.pause(200), { event: "update", text: "打开日历", version: 1, draft: "" });
  assert.equal(d.pause(400).event, undefined);
  assert.equal(d.advance("打开日历，", false).event, undefined);
  assert.equal(d.advance("打开日历，切换到周视图", false).event, undefined);
  assert.equal(d.pause(200).text, "打开日历，切换到周视图");
  assert.equal(d.advance("打开日历切换到周视图。", true).version, 2);
});

test("a stable action can start without silence but an arbitrary common prefix cannot", () => {
  const d = new Dictation();
  d.advance("帮我打开通讯录", false);
  assert.equal(d.advance("帮我打开通讯录", false).text, "帮我打开通讯录");
  const other = new Dictation();
  other.advance("搜索充电", false);
  assert.equal(other.advance("搜索充电宝", false).event, undefined);
  assert.equal(other.pause(200).text, "搜索充电宝");
});

test("soft cuts avoid unfinished language, quoted commands, URLs, units and numbers", () => {
  for (const words of [
    "帮我打开",
    "帮我去",
    "帮我搜索出差用的",
    "把邮件发给",
    "搜索两万",
    "输入1.",
    "价格是1.5",
    "输入1,000",
    "打开https://example.com/a?x=1",
    "输入“打开日历然后搜索",
    "输入打开日历然后搜索",
    "搜索充电宝不要",
    "我要把",
  ]) {
    const d = new Dictation();
    assert.equal(d.advance(words, false).event, undefined, words);
    assert.equal(d.advance(words, false).event, undefined, words);
    assert.equal(d.pause(400).event, undefined, words);
  }
});

test("silence never counts as the second observation of a rewrite", () => {
  const d = new Dictation();
  d.advance("打开相册", false);
  assert.equal(d.pause(200).version, 1);
  assert.equal(d.advance("打开相机", false).event, "hold");
  assert.equal(d.pause(400).event, undefined);
  assert.equal(d.advance("打开相机然后查看照片", false).text, "打开相机");
  assert.equal(d.advance("打开相机然后查看照片", true).version, 3);
});

test("pending correction never commits the unchanged action preceding a partial name", () => {
  const d = new Dictation();
  d.advance("打开通讯录然后找到小王，", false);
  assert.equal(d.advance("打开通讯录然后找到小张", false).event, "hold");
  assert.equal(d.advance("打开通讯录然后找到小张的", false).event, undefined);
  assert.equal(d.advance("打开通讯录然后找到小张的电话", true).version, 2);
});

test("a short pause carries through a delayed transcript and an incomplete clause waits", () => {
  const d = new Dictation();
  assert.equal(d.advance("帮我去", false, 200).event, undefined);
  assert.equal(d.advance("帮我去图书馆", false, 200).event, "update");
  assert.equal(d.advance("帮我去图书馆", true).version, 1);
  const noun = new Dictation();
  noun.advance("蓝色帆布包", false);
  assert.equal(noun.pause(200).event, undefined);
  assert.equal(noun.pause(400).event, "update");
});

test("verbs inside a search query are not separate commands", () => {
  for (const [head, rest] of [
    ["搜索周末", "去北京的火车票"],
    ["查找如何", "打开文档"],
  ]) {
    const d = new Dictation();
    d.advance(head, false);
    assert.equal(d.advance(head + rest, false).event, undefined);
    assert.equal(d.pause(200).text, head + rest);
  }
});
