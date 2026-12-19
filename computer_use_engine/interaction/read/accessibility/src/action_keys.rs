// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! A callable spelling belongs to one element's complete observed catalogue.
//! Keep provider keys opaque throughout inference, comparison and dispatch.

use std::borrow::Cow;
use std::collections::{HashMap, HashSet};

use sha2::{Digest, Sha256};

use crate::value::Value;

fn identifier(name: &str) -> bool {
    name.starts_with(|c: char| c.is_ascii_alphabetic())
        && name.bytes().all(|c| c.is_ascii_alphanumeric() || b"._- ".contains(&c))
        && name.trim() == name
}

fn english(label: &str) -> Option<&str> {
    Some(match label {
        "删除" | "刪除" | "削除" | "Supprimer" | "Löschen" | "Eliminar" => "Delete",
        "打开" | "打開" => "Open",
        "关闭" | "關閉" => "Close",
        "显示菜单" | "顯示選單" => "ShowMenu",
        "编辑" | "編輯" => "Edit",
        "复制" | "複製" => "Copy",
        "粘贴" | "貼上" => "Paste",
        "剪切" | "剪下" => "Cut",
        "取消" => "Cancel",
        "共享" | "分享" => "Share",
        "重命名" | "重新命名" => "Rename",
        "移动" | "移動" => "Move",
        "添加" | "新增" => "Add",
        "展开" | "展開" => "Expand",
        "折叠" | "收合" => "Collapse",
        value if identifier(value) => value,
        _ => return None,
    })
}

fn name(item: &Value) -> Option<&str> {
    item.get("key").or_else(|| item.get("name"))?.as_str()
}

/// Native name -> public key. Reserve names and callable descriptions first. Disambiguate by
/// identity, never by the order in which a provider enumerated its actions.
pub(crate) fn aliases(items: &[Value]) -> HashMap<&str, String> {
    let mut result = HashMap::new();
    if items.iter().filter_map(name).all(identifier) {
        return result;
    }
    let mut reserved: HashSet<_> = items.iter().filter_map(name).map(str::to_owned).collect();
    let mut descriptions = HashMap::new();
    let mut proposed = HashMap::new();
    for item in items {
        let Some(raw) = name(item) else { continue };
        let description = item.get("description").and_then(Value::as_str);
        if let Some(text) = description {
            if descriptions.insert(text, raw).is_some_and(|owner| owner != raw) {
                reserved.insert(text.to_owned());
            }
        }
        if identifier(raw) { continue; }
        let label = description.and_then(english).or_else(|| english(raw));
        proposed.entry(raw).and_modify(|prior| {
            if *prior != label { *prior = None; }
        }).or_insert(label);
    }
    let mut unique = HashSet::new();
    for &label in proposed.values().flatten() {
        if !unique.insert(label) { reserved.insert(label.to_owned()); }
    }
    let mut names: Vec<_> = proposed.into_iter().collect();
    names.sort_unstable();
    for (raw, label) in names {
        let mut claim = |key: &str| {
            descriptions.get(key).is_none_or(|owner| *owner == raw) && reserved.insert(key.to_owned())
        };
        let key = if let Some(label) = label.filter(|s| claim(s)) {
            label.to_owned()
        } else {
            let digest = Sha256::digest(raw.as_bytes());
            let mut key = format!("{}_{:08x}", label.unwrap_or("CustomAction"),
                u32::from_be_bytes(digest[..4].try_into().unwrap()));
            while !claim(&key) { key.push('_'); }
            key
        };
        result.insert(raw, key);
    }
    result
}

/// Identity mappings also pin a named action against later description matches.
pub(crate) fn bindings(catalogue: &Value) -> HashMap<String, &str> {
    let rows = items(catalogue);
    let native = rows.iter().filter_map(name).filter(|raw| identifier(raw));
    aliases(rows).into_iter().map(|(raw, key)| (key, raw))
        .chain(native.map(|raw| (raw.to_owned(), raw))).collect()
}

pub(crate) fn explanation<'a>(item: &'a Value, key: &str) -> Option<&'a str> {
    let text = item.get("description")?.as_str()?.trim();
    if text.is_empty() || Some(text) == name(item) || english(text) == Some(key) {
        return None;
    }
    Some(text)
}

pub(crate) fn items(catalogue: &Value) -> &[Value] {
    catalogue.get("items").unwrap_or(catalogue).as_seq().unwrap_or_default()
}

pub(crate) fn set_key(row: &mut Value, key: &str) {
    let Some(raw) = name(row) else { return };
    let same_label = row.get("label").and_then(Value::as_str) == Some(raw);
    let field = if row.get("key").is_some() { "key" } else { "name" };
    if let Some(value) = row.get_mut(field) { *value = Value::text(key.to_owned()); }
    if same_label {
        if let Some(value) = row.get_mut("label") { *value = Value::text(key.to_owned()); }
    }
}

/// Preserve descriptions, availability, order and coverage in read_details.
pub(crate) fn details(catalogue: &Value) -> Cow<'_, Value> {
    let keys = aliases(items(catalogue));
    if keys.is_empty() { return Cow::Borrowed(catalogue); }
    let mut display = catalogue.clone();
    if let Some(Value::Seq(rows)) = display.get_mut("items") {
        for row in rows {
            if let Some(key) = name(row).and_then(|raw| keys.get(raw)) {
                set_key(row, key);
            }
        }
    }
    Cow::Owned(display)
}
