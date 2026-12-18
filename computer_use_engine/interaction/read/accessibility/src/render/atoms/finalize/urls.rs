// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Move a URL to details only if every same-caption peer is known and identical.

use std::collections::{HashMap, HashSet};

use crate::{
    numbering::NodeId,
    projection::{equals_joined, Projection},
    render::lines::{embedded, role, Fields},
    value::{TextValue, Value},
};

use super::super::{demand::{Choice, Subject}, AtomOptions};
use super::{complete_field, AtomFinalizeOptions, Result, TextError};

struct Source<'a> {
    token: &'a str,
    scope: NodeId,
    url: Option<&'a str>,
    complete: bool,
}

fn string(value: &str) -> Value {
    Value::Text(value.into())
}

fn map<const N: usize>(items: [(&str, Value); N]) -> Value {
    Value::Map(
        items
            .into_iter()
            .map(|(key, value)| (key.to_owned(), value))
            .collect(),
    )
}

fn capture_sources<'a>(
    projection: &Projection,
    options: &'a AtomFinalizeOptions<'a>,
) -> Result<HashMap<NodeId, Source<'a>>> {
    let Some(snapshot) = options.snapshot else {
        return Ok(HashMap::new());
    };
    let Some(semantic) = options.semantic else {
        return Ok(HashMap::new());
    };
    let refs = semantic
        .get("refs")
        .and_then(Value::as_map)
        .ok_or(TextError::Invalid("URL reference index"))?;
    let mut counts = HashMap::new();
    for (_, token) in refs {
        if let Some(token) = token.as_str() {
            *counts.entry(token).or_insert(0) += 1;
        }
    }
    let refs: HashMap<_, _> = refs
        .iter()
        .filter_map(|(reference, token)| token.as_str().map(|token| (reference.as_str(), token)))
        .collect();
    let facts: HashMap<_, _> = snapshot
        .facts
        .seq("nodes")
        .iter()
        .filter_map(|node| Some((node.text("node")?, node)))
        .collect();
    let native: HashMap<_, _> = snapshot
        .observation
        .get("nodes")
        .and_then(Value::as_map)
        .ok_or(TextError::Invalid("URL native nodes"))?
        .iter()
        .map(|(token, node)| (token.as_str(), node))
        .collect();
    let normalized: HashMap<_, _> = semantic
        .seq("fields")
        .iter()
        .filter_map(|row| {
            (row.text("key") == Some("url")).then_some(())?;
            Some((row.text("ref")?, row.get("value")?))
        })
        .collect();
    let mut global_gap = false;
    let mut blocked = HashSet::new();
    for issue in snapshot.observation.seq("issues") {
        let path = issue.seq("path");
        if path.is_empty()
            || matches!(path, [group] if group.as_str() == Some("nodes"))
                && issue.text("state") != Some("partial")
        {
            global_gap = true;
        }
        if path.len() >= 2
            && path[0].as_str() == Some("nodes")
            && (path.len() == 2 || path[2].as_str() == Some("url"))
        {
            if let Some(token) = path[1].as_str() {
                blocked.insert(token);
            }
        }
    }
    let mut sources = HashMap::new();
    for id in &projection.source_order {
        let node = projection
            .node(*id)
            .ok_or(TextError::Invalid("URL source node"))?;
        let Some(&token) = refs.get(node.reference.as_str()) else {
            continue;
        };
        if options.tokens.get(id.0).map(String::as_str) != Some(token) {
            return Err(TextError::Invalid("URL source identity"));
        }
        let url = native.get(token).and_then(|node| node.text("url"));
        let status = facts
            .get(token)
            .and_then(|node| node.get("fieldStatus"))
            .and_then(|statuses| statuses.get("url"));
        let complete = !global_gap
            && !blocked.contains(token)
            && counts.get(token) == Some(&1)
            && url.is_some()
            && status.is_none()
            && normalized.get(node.reference.as_str()).is_some_and(|row| {
                row.text("field") == Some("url")
                    && row.text("node") == Some(token)
                    && matches!(row.seq("path"), [key] if key.as_str() == Some("url"))
                    && row.text("normalized") == url
            });
        sources.insert(
            *id,
            Source {
                token,
                scope: node.scope,
                url,
                complete,
            },
        );
    }
    Ok(sources)
}

#[derive(Clone)]
pub(crate) struct Caption {
    pub(crate) text: TextValue,
    pub(crate) complete: bool,
}

#[derive(Default)]
pub(crate) struct UrlPlan {
    pub(crate) destinations: Vec<Value>,
    pub(crate) peer_groups: Vec<Vec<NodeId>>,
    pub(crate) selected: Vec<NodeId>,
}

fn caption_complete(
    projection: &Projection,
    id: NodeId,
    field: &str,
    value: &str,
    preview: bool,
    options: &AtomFinalizeOptions<'_>,
) -> bool {
    if options
        .disclosure
        .is_some_and(|disclosure| disclosure.get(id, field).is_some())
        || preview
    {
        return false;
    }
    let presented = projection
        .node(id)
        .and_then(|node| node.provenance.iter().find(|(name, _)| name == field));
    let Some((_, presented)) = presented else {
        return false;
    };
    let same = if let Some(separator) = &presented.separator {
        presented.parts.iter().all(|part| part.value.as_str().is_some())
            && equals_joined(value, presented.parts.iter().filter_map(|part| part.value.as_str()), separator)
    } else {
        presented.parts.first().and_then(|part| part.value.as_str()) == Some(value)
    };
    same && complete_field(projection, id, field, options.evidence)
}

fn context(
    id: NodeId,
    projection: &Projection,
    parents: &HashMap<NodeId, Option<NodeId>>,
    captions: &HashMap<NodeId, Vec<Caption>>,
    contexts: &mut HashMap<NodeId, Option<NodeId>>,
) -> Result<Option<NodeId>> {
    if let Some(context) = contexts.get(&id) {
        return Ok(*context);
    }
    let mut trail = Vec::new();
    let mut current = *parents
        .get(&id)
        .ok_or(TextError::Invalid("URL projected parent"))?;
    while let Some(parent) = current {
        let node = projection
            .node(parent)
            .ok_or(TextError::Invalid("URL peer parent"))?;
        if role(node) != "group"
            || captions.contains_key(&parent)
            || node
                .text("spatialPosition")
                .is_some_and(|value| !value.is_empty())
        {
            break;
        }
        if let Some(context) = contexts.get(&parent) {
            current = *context;
            break;
        }
        trail.push(parent);
        current = *parents
            .get(&parent)
            .ok_or(TextError::Invalid("URL peer hierarchy"))?;
    }
    contexts.insert(id, current);
    contexts.extend(trail.into_iter().map(|parent| (parent, current)));
    Ok(current)
}

type PeerKey<'a> = (NodeId, Option<NodeId>, Vec<&'a str>);

fn published_ref(projection: &Projection, id: NodeId) -> Result<&str> {
    projection
        .node(id)
        .map(|node| node.reference.as_str())
        .ok_or(TextError::Invalid("URL reference"))
}

fn scope(projection: &Projection, options: &AtomFinalizeOptions<'_>, id: NodeId) -> Result<Value> {
    let snapshot = options
        .snapshot
        .ok_or(TextError::Invalid("URL source capture"))?;
    let session = snapshot
        .observation
        .text("session")
        .ok_or(TextError::Invalid("URL session"))?;
    let observation = snapshot
        .observation
        .text("id")
        .ok_or(TextError::Invalid("URL observation"))?;
    Ok(Value::Seq(vec![
        string(session),
        string(observation),
        string(published_ref(projection, id)?),
    ]))
}

/// Compare the original URL evidence against captions emitted by a specific
/// renderer. The producer retains ownership of its caption text and field slots.
pub(crate) fn plan_urls(
    projection: &Projection,
    options: &AtomFinalizeOptions<'_>,
    order: &[NodeId],
    parents: &HashMap<NodeId, Option<NodeId>>,
    captions: &HashMap<NodeId, Vec<Caption>>,
    candidates: &[NodeId],
) -> Result<UrlPlan> {
    if !options.compact {
        return Ok(UrlPlan::default());
    }
    let sources = capture_sources(projection, options)?;
    plan_url_sources(
        projection, options, order, parents, captions, candidates, &sources,
    )
}

fn plan_url_sources(
    projection: &Projection,
    options: &AtomFinalizeOptions<'_>,
    order: &[NodeId],
    parents: &HashMap<NodeId, Option<NodeId>>,
    captions: &HashMap<NodeId, Vec<Caption>>,
    candidates: &[NodeId],
    sources: &HashMap<NodeId, Source<'_>>,
) -> Result<UrlPlan> {
    if sources.is_empty() {
        return Ok(UrlPlan::default());
    }
    let mut contexts = HashMap::new();
    let mut groups: HashMap<PeerKey<'_>, Vec<NodeId>> = HashMap::new();
    for id in order {
        let (Some(source), Some(fragments)) = (sources.get(id), captions.get(id)) else {
            continue;
        };
        let parent = context(*id, projection, parents, captions, &mut contexts)?;
        let text = fragments.iter().map(|caption| caption.text.as_str()).collect();
        groups.entry((source.scope, parent, text)).or_default().push(*id);
    }

    // Every peer participates, including non-links and incomplete sources.
    // Once equality is proven only the IDs are needed for candidate selection.
    let mut approved = HashSet::new();
    let mut plan = UrlPlan::default();
    for peers in groups.into_values() {
        let first = &sources[&peers[0]];
        if !first.complete || !peers.iter().all(|peer| {
            let source = &sources[peer];
            source.complete && source.url == first.url
        }) {
            continue;
        }
        approved.extend(peers.iter().copied());
        if projection.options.trace {
            plan.peer_groups.push(peers);
        }
    }
    for &id in candidates {
        let node = projection
            .node(id)
            .ok_or(TextError::Invalid("URL candidate node"))?;
        let (Some(source), Some(fragments)) = (sources.get(&id), captions.get(&id)) else {
            continue;
        };
        if !approved.contains(&id)
            || !matches!(role(node), "link" | "image")
            || source.url.is_none_or(str::is_empty)
            || source.url != node.text("url")
            || !fragments.iter().any(|fragment| fragment.complete)
        {
            continue;
        }
        // Accounting verifies this exact occurrence against the native path,
        // scope and URL. The caption already has a field provenance record.
        plan.destinations.push(map([
            ("ref", string(published_ref(projection, id)?)),
            ("native", string(source.token)),
            ("scope", scope(projection, options, source.scope)?),
            ("path", Value::Seq(vec![string("url")])),
            ("url", node.field("url").cloned().unwrap_or(Value::Null)),
            ("readState", string("complete")),
            ("status", Value::Null),
        ]));
        plan.selected.push(id);
    }
    if !plan.peer_groups.is_empty() {
        let selected: HashSet<_> = plan.selected.iter().copied().collect();
        plan.peer_groups.retain(|peers| peers.iter().any(|id| selected.contains(id)));
        plan.peer_groups.sort_unstable_by_key(|peers| peers[0].0);
    }
    Ok(plan)
}

/// Peer equality uses only selected, complete caption sources. No URL slot
/// or other display object is needed to establish that an entry may defer.
pub(in crate::render::atoms) fn select_urls(
    projection: &Projection, context: &AtomFinalizeOptions<'_>, options: &AtomOptions<'_>,
    subjects: &[Subject], choices: &[Choice], candidates: &[NodeId],
) -> Result<UrlPlan> {
    if !context.compact { return Ok(UrlPlan::default()); }
    let sources = capture_sources(projection, context)?;
    if sources.is_empty() { return Ok(UrlPlan::default()); }
    let mut order = Vec::with_capacity(subjects.len());
    let mut parents = HashMap::with_capacity(subjects.len());
    let mut captions = HashMap::new();
    for subject in subjects {
        let id = subject.id;
        order.push(id);
        parents.insert(id, subject.parent);
        let node = projection.node(id).ok_or(TextError::Invalid("URL subject"))?;
        let mut fragments = Vec::new();
        for choice in &choices[subject.choices.clone()] {
            let Choice::Show(field) = choice else { continue };
            if !matches!(field.key, "name" | "description" | "value") { continue; }
            let Some(text) = field.text(node).filter(|s| !s.is_empty()) else { continue };
            let preview = options.compact && options.captured_details && field.protection.is_none()
                && embedded(text).is_some();
            let complete = caption_complete(projection, id, field.key, text, preview, context);
            let text = match node.field(field.key) {
                Some(Value::Text(value)) if value.as_str() == text => value.clone(),
                _ => TextValue::from(text),
            };
            fragments.push(Caption { text, complete });
        }
        if !fragments.is_empty() { captions.insert(id, fragments); }
    }
    plan_url_sources(projection, context, &order, &parents, &captions, candidates, &sources)
}
