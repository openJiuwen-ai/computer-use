// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// These cues apply only to interim text. The final transcript is authoritative.
const action =
  /^(?:打开|启动|切换到|转到|进入|访问|找到|查找|查看|搜索|搜一下|选择|点击|新建|创建|设置|改成|换成|关闭|返回|复制|粘贴|写入|输入|发给|发送给|用|使用|通过|去|到|在|找|搜|查)/u;
const transition =
  /然后|接着|再帮我|接下来|并且|之后|帮我|给我|帮忙|再(?=打开|查|搜|看|去|点|选|把|用|切)|打开|进入|访问|找到|查找|查看|搜索|搜一下|选择|点击|新建|创建|切换到|转到|改成|换成|关闭|返回|复制|粘贴|输入|发给|去|到/gu;
const lead =
  /^(?:然后|接着|接下来|并且|之后|再|请|帮我|帮忙|给我|麻烦你|我想|我要|先|[上里中](?=搜索|查看|点击|选择|查找))+/u;
const incomplete =
  /(?:的|地|得|用来|用于|把|从|在|到|和|或|给|往|向|让|跟|对|为|用|去|将|要|不要|别|不|帮我|然后|接着|再|例如|叫做|的是|以及|一个|一条|一份|一个新的|打开|切换|搜索|查找|输入|选择|点击|发给|发送|改成|换成|新建|创建|[.:：/，,])$/u;
const literal = /^(?:输入|写入|填写|粘贴|键入|内容是|正文是|标题是)/u;
const numberEnd = /[\d零〇一二三四五六七八九十百千万亿两点]$/u;

export function unfinishedTail(text: string, mark = "") {
  const clause = text.replace(/\s+/gu, "").replace(/[，。！？；,.!?;]+$/u, "").replace(lead, "");
  if (!clause || incomplete.test(clause)) return true;
  // A clause separator can finish an explicit decimal value for dictation.
  // A pause or an automatic full stop alone cannot disambiguate a number.
  if (/[，,；;]/u.test(mark) && literal.test(clause) && /\d\.\d+$/u.test(clause)) return false;
  return numberEnd.test(clause);
}

// 0: incomplete or ambiguous, 1: phrase, 2: action with a plausible object.
function shape(text: string) {
  if (unfinishedTail(text)) return 0;
  const clause = text.replace(/\s+/gu, "").replace(lead, "");
  if (/^(?:继续|返回|撤销|取消|停下|暂停|停止|刷新|重试|下一页|上一页)$/u.test(clause)) return 2;
  const verb = action.exec(clause)?.[0];
  if (!verb) return clause.length >= 4 && /\p{Script=Han}/u.test(clause) ? 1 : 0;
  const object = clause.slice(verb.length);
  return object.length >= 2 && /[\p{L}\p{S}]/u.test(object) ? 2 : 0;
}

export function softBoundary(words: string, previous: string, from: number, quietMs: number) {
  const rest = words.slice(from);
  // Do not interpret actions inside dictated text, quoted strings, or web addresses.
  if (!rest || /[“”‘’「」『』"'《》]|https?:|www\.|[a-z0-9]\.[a-z]/iu.test(rest)) return;
  let stable = 0;
  while (stable < words.length && words[stable] === previous[stable]) stable++;
  const body = rest.trim().replace(lead, "");
  const value = shape(rest);
  if (value && words === previous && quietMs >= (value === 2 ? 200 : 400))
    return { end: words.length, reason: "短停顿" };
  if (value === 2 && body.length >= 3 && previous === words && !literal.test(body))
    return { end: words.length, reason: "连续稳定" };
  if (stable <= from || literal.test(body)) return;

  // Prefer the latest complete action whose entire prefix survived this ASR revision.
  let end = 0;
  for (const match of rest.matchAll(transition)) {
    const left = rest.slice(0, match.index).trimEnd();
    if (!left) continue;
    const connector = /^(然后|接着|接下来|并且|之后|再|再帮我)$/u.test(match[0]);
    // "搜索周末去北京" contains a verb inside the query. Only a separate
    // connector gives us enough evidence to end that query without a pause.
    if (!connector && /^(搜索|查找|搜一下|搜)/u.test(left.replace(lead, ""))) continue;
    const prefix = /^(搜索|查找|查看|点击|选择)/u.test(match[0]) ? left.replace(/[上里中]$/u, "") : left;
    const index = from + prefix.length;
    if (index > stable) break;
    const strength = shape(prefix);
    if (strength === 2 || (strength && connector)) end = index;
  }
  if (end) return { end, reason: "后续动作" };
}
