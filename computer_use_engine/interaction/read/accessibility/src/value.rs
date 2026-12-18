// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Ordered observation data with ownership independent of the Python interpreter.

use std::{fmt, ops::Deref, sync::Arc};

pub(super) mod decimal;
pub(super) mod diagnostic;
pub(crate) mod positions;

mod inline {
    // Fit common identifiers and command names inside Value's scalar storage.
    const CAPACITY: usize = 22;

    #[derive(Clone, Copy)]
    pub(crate) struct Text {
        len: u8,
        bytes: [u8; CAPACITY],
    }

    impl Text {
        #[inline]
        pub(super) fn new(source: &str) -> Option<Self> {
            if source.len() > CAPACITY { return None; }
            let mut bytes = [0; CAPACITY];
            bytes[..source.len()].copy_from_slice(source.as_bytes());
            Some(Self { len: source.len() as u8, bytes })
        }

        #[inline]
        pub(super) fn as_str(&self) -> &str {
            let bytes = &self.bytes[..usize::from(self.len)];
            // SAFETY: new copies an entire &str, never a truncated prefix.
            // Both fields are private and no mutable view escapes this module.
            unsafe { std::str::from_utf8_unchecked(bytes) }
        }
    }
}

/// Move medium strings and share large source buffers across normalization,
/// the ledger, presentation and deferred details.
#[derive(Clone)]
pub(crate) enum TextValue {
    Inline(inline::Text),
    Owned(String),
    Shared(Arc<String>),
}

impl TextValue {
    #[inline]
    pub(crate) fn inline(text: &str) -> Option<Self> { inline::Text::new(text).map(Self::Inline) }

    #[inline]
    pub(crate) fn as_str(&self) -> &str {
        match self {
            Self::Inline(value) => value.as_str(),
            Self::Owned(value) => value,
            Self::Shared(value) => value,
        }
    }
}

impl From<String> for TextValue {
    fn from(value: String) -> Self {
        if let Some(short) = Self::inline(&value) { return short; }
        if value.len() >= 512 { Self::Shared(Arc::new(value)) } else { Self::Owned(value) }
    }
}

impl From<&str> for TextValue {
    fn from(value: &str) -> Self { Self::inline(value).unwrap_or_else(|| value.to_owned().into()) }
}

impl From<&String> for TextValue {
    fn from(value: &String) -> Self { value.as_str().into() }
}

impl From<&TextValue> for TextValue {
    fn from(value: &TextValue) -> Self { value.clone() }
}

impl Deref for TextValue {
    type Target = str;
    fn deref(&self) -> &Self::Target { self.as_str() }
}

impl AsRef<str> for TextValue {
    fn as_ref(&self) -> &str { self.as_str() }
}

impl<T: AsRef<str> + ?Sized> PartialEq<T> for TextValue {
    fn eq(&self, other: &T) -> bool { self.as_str() == other.as_ref() }
}

impl Eq for TextValue {}

impl std::hash::Hash for TextValue {
    fn hash<H: std::hash::Hasher>(&self, state: &mut H) { self.as_str().hash(state); }
}

impl From<TextValue> for String {
    fn from(value: TextValue) -> Self {
        match value {
            TextValue::Inline(s) => s.as_str().to_owned(),
            TextValue::Owned(s) => s,
            TextValue::Shared(s) => Arc::unwrap_or_clone(s),
        }
    }
}

impl fmt::Debug for TextValue {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result { fmt::Debug::fmt(self.as_str(), f) }
}

impl fmt::Display for TextValue {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result { f.write_str(self.as_str()) }
}

#[derive(Clone, Debug, PartialEq)]
pub(crate) enum Value {
    Null,
    Bool(bool),
    Int(i64),
    BigInt(String),
    Float(f64),
    Text(TextValue),
    Bytes(Vec<u8>),
    Seq(Vec<Value>),
    Map(Vec<(String, Value)>),
}

impl Value {
    pub(crate) fn text(value: String) -> Self { Self::Text(value.into()) }

    pub(crate) fn get(&self, name: &str) -> Option<&Self> {
        self.as_map()?.iter().find(|(key, _)| key == name).map(|(_, value)| value)
    }

    pub(crate) fn get_mut(&mut self, name: &str) -> Option<&mut Self> {
        let Self::Map(items) = self else { return None };
        items.iter_mut().find(|(key, _)| key == name).map(|(_, value)| value)
    }

    pub(crate) fn as_bool(&self) -> Option<bool> {
        match self {
            Self::Bool(value) => Some(*value),
            _ => None,
        }
    }

    pub(crate) fn as_i64(&self) -> Option<i64> {
        match self {
            Self::Int(value) => Some(*value),
            _ => None,
        }
    }

    pub(crate) fn as_i128(&self) -> Option<i128> {
        match self {
            Self::Int(value) => Some(i128::from(*value)),
            Self::BigInt(value) => value.parse().ok(),
            _ => None,
        }
    }

    pub(crate) fn from_i128(value: i128) -> Self {
        i64::try_from(value).map(Self::Int).unwrap_or_else(|_| Self::BigInt(value.to_string()))
    }

    pub(crate) fn as_str(&self) -> Option<&str> {
        match self {
            Self::Text(value) => Some(value),
            _ => None,
        }
    }

    pub(crate) fn as_seq(&self) -> Option<&[Self]> {
        match self {
            Self::Seq(items) => Some(items),
            _ => None,
        }
    }

    pub(crate) fn as_map(&self) -> Option<&[(String, Self)]> {
        match self {
            Self::Map(items) => Some(items),
            _ => None,
        }
    }
}

/// The numbered semantic roots follow AX containment. Release them without
/// putting one destructor frame per ancestor on the SDK worker stack.
pub(crate) struct SemanticTree(Value);

impl From<Value> for SemanticTree {
    fn from(value: Value) -> Self { Self(value) }
}

impl Deref for SemanticTree {
    type Target = Value;

    fn deref(&self) -> &Value { &self.0 }
}

impl SemanticTree {
    pub(crate) fn get_mut(&mut self, name: &str) -> Option<&mut Value> { self.0.get_mut(name) }
}

// Only a second *live* publication can require another set of numbered
// metadata. As for destruction, bound the stack independently of AX depth.
impl Clone for SemanticTree {
    fn clone(&self) -> Self {
        fn header(value: &Value, excluded: &str) -> Value {
            let Some(items) = value.as_map() else { return value.clone() };
            Value::Map(items.iter().map(|(key, entry)| {
                let value = if key == excluded { Value::Seq(Vec::new()) } else { entry.clone() };
                (key.clone(), value)
            }).collect())
        }
        let mut result = Self(header(self, "roots"));
        let mut pending = vec![(&self.0, &mut result.0, "roots")];
        while let Some((source, target, field)) = pending.pop() {
            let Some(children) = source.get(field).and_then(Value::as_seq) else { continue };
            let Some(Value::Seq(copies)) = target.get_mut(field) else { continue };
            copies.extend(children.iter().map(|child| header(child, "children")));
            pending.extend(children.iter().zip(copies).map(|(child, copy)| (child, copy, "children")));
        }
        result
    }
}

impl Drop for SemanticTree {
    fn drop(&mut self) {
        let Some(Value::Seq(roots)) = self.0.get_mut("roots") else { return; };
        let mut pending = std::mem::take(roots);
        while let Some(mut node) = pending.pop() {
            if let Some(Value::Seq(children)) = node.get_mut("children") {
                pending.append(children);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn long_source_values_share_the_original_buffer_through_projection_and_ledger_copies() {
        let source = Value::Text("中a😀".repeat(65_536).into());
        let copy = source.clone();
        assert_eq!(source, copy);
        assert_eq!(source.as_str().unwrap().as_ptr(), copy.as_str().unwrap().as_ptr());
        drop(source);
        assert_eq!(copy.as_str().unwrap().len(), 524_288);
    }

    #[test]
    fn common_provider_strings_fit_in_the_value_and_keep_utf8_and_embedded_nuls() {
        use std::mem::size_of;

        let raw = r#"["AXPress","按钮😀","a\u0000b","1234567890123456789012"]"#;
        let decoded = crate::wire::decode_json(raw.as_bytes()).unwrap();
        let array = decoded.as_seq().unwrap();
        assert!(size_of::<Value>() <= 32);
        for (item, expected) in array.iter().zip(["AXPress", "按钮😀", "a\0b", "1234567890123456789012"]) {
            let local = item.clone();
            let text = local.as_str().unwrap();
            let start = std::ptr::from_ref(&local).addr();
            assert_eq!(text, expected);
            assert!(text.as_ptr().addr() >= start && text.as_ptr().addr() + text.len() <= start + size_of::<Value>(),
                "unexpected separate allocation for {expected:?} (value size {})", size_of::<Value>());
        }
        for len in [0, 21, 22, 23, 511, 512] {
            let source = "a".repeat(len);
            let text = TextValue::from(source.as_str());
            assert_eq!(text, TextValue::from(source.clone()));
            assert_eq!(String::from(text), source);
        }
    }

    #[test]
    fn deep_semantic_tree_releases_on_an_sdk_worker_stack() {
        std::thread::Builder::new().stack_size(512 * 1024).spawn(|| {
            let mut root = Value::Null;
            for _ in 0..20_000 {
                root = Value::Map(vec![("children".to_owned(), Value::Seq(vec![root]))]);
            }
            drop(SemanticTree::from(Value::Map(vec![("roots".to_owned(), Value::Seq(vec![root]))])));
        }).unwrap().join().unwrap();
    }
}
