// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Resolve only requested boundaries. A very long document normally needs
//! four positions. Editors can report many overlapping selections in any
//! order. Resolve their distinct endpoints together in a single scan.

use std::collections::BTreeMap;

#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub(crate) struct Position {
    pub(crate) character: usize,
    pub(crate) byte: usize,
}

pub(crate) fn byte_at(value: &str, count: usize, at: usize) -> Option<usize> {
    if at > count { return None; }
    if count == value.len() || at == 0 { return Some(at); }
    if at == count { return Some(value.len()); }
    let mut indices = value.char_indices();
    let (byte, _) = if at <= count / 2 { indices.nth(at)? } else { indices.nth_back(count - at - 1)? };
    Some(byte)
}

pub(crate) fn locate(
    value: &str, count: usize, utf16: bool, requested: impl IntoIterator<Item = usize>,
) -> Option<BTreeMap<usize, Position>> {
    let mut result: BTreeMap<_, _> = requested.into_iter().map(|at| (at, Position::default())).collect();
    if !utf16 && result.len() <= 8 {
        for (&at, position) in &mut result {
            *position = Position { character: at, byte: byte_at(value, count, at)? };
        }
        return Some(result);
    }
    let mut chars = value.chars();
    let mut position = Position::default();
    let mut units = 0;
    for (&at, output) in &mut result {
        while units < at {
            let character = chars.next()?;
            units += if utf16 { character.len_utf16() } else { 1 };
            position.character += 1;
            position.byte += character.len_utf8();
        }
        // A half surrogate is not an editor boundary.
        if units != at { return None; }
        *output = position;
    }
    Some(result)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sparse_and_many_endpoints_match_every_unicode_and_utf16_boundary() {
        for value in ["", "ascii", "你a😀b", "שָׁלוֹם\n🧑‍💻\t\r\n中💡z"] {
            let count = value.chars().count();
            let pairs: Vec<_> = value.char_indices().map(|(byte, _)| byte).chain([value.len()]).enumerate().collect();
            for utf16 in [false, true] {
                let expected = pairs.iter().map(|&(character, byte)| {
                    let units = if utf16 { value[..byte].encode_utf16().count() } else { character };
                    (units, Position { character, byte })
                }).collect::<BTreeMap<_, _>>();
                let units = expected.keys().copied().rev().chain([0, 0]);
                assert_eq!(locate(value, count, utf16, units).unwrap(), expected);
                for at in 0..=*expected.keys().next_back().unwrap() + 1 {
                    let single = locate(value, count, utf16, [at, at]).map(|found| found[&at]);
                    assert_eq!(single.as_ref(), expected.get(&at));
                }
            }
        }
    }
}
