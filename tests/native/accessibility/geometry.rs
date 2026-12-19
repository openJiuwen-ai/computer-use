// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

    #[test]
    fn horizontal_evidence_survives_transform_without_entering_the_layout() {
        let capture = json(r#"{
            "coordinate_spaces":{
                "s":{"y_direction":"up"},
                "flipped":{"y_direction":"down","parent":"s","to_parent":[-2,0,0,3,40,2]},
                "rotated":{"y_direction":"down","parent":"s","to_parent":[0,1,-1,0,0,0]},
                "cycle":{"y_direction":"down","parent":"cycle","to_parent":[1,0,0,1,0,0]}
            },
            "issues":[{"path":["nodes","broken","geometry","bounds"],"state":"partial"}],
            "nodes":{
                "flat":{"geometry":{"bounds":{"space":"flipped","x":4,"y":5,"width":6,"height":0}}},
                "missing":{"geometry":{"bounds":{"space":"s","x":4,"y":5,"width":6}}},
                "rotated":{"geometry":{"bounds":{"space":"rotated","x":4,"y":5,"width":6,"height":0}}},
                "broken":{"geometry":{"bounds":{"space":"s","x":4,"y":5,"width":6,"height":0}}},
                "point":{"geometry":{"bounds":{"space":"s","x":4,"y":5,"width":0,"height":0}}},
                "invalid":{"geometry":{"bounds":{"space":"s","x":4,"y":5,"width":6,"height":0,"valid":false}}},
                "cycle":{"geometry":{"bounds":{"space":"cycle","x":4,"y":5,"width":6,"height":0}}},
                "hidden":{"geometry":{"bounds":{"space":"s","x":4,"y":5,"width":6,"height":0}},"states":{"offscreen":true}}
            }
        }"#);
        let index = collect_bounds(&capture);
        assert!(index.layout.is_empty() && index.excluded.is_empty());
        assert_eq!(index.status[0].shape, Shape::ZeroHeight);
        assert_eq!(index.status[0].conversion, Conversion::NoArea);
        assert_eq!(index.segments.get(NodeId(0)),
            Some(&Box { space: "s".into(), x: 20., y: -17., width: 12., height: 0. }));
        assert!((1..8).all(|n| index.segments.get(NodeId(n)).is_none()));
    }

    #[test]
    fn geometry_keeps_original_shape_separate_from_conversion_and_visibility() {
        let capture = json(r#"{
            "coordinate_spaces":{
                "screen":{"y_direction":"down"},
                "a":{"y_direction":"up","parent":"b","to_parent":[1,0,0,1,0,0]},
                "b":{"y_direction":"down","parent":"a","to_parent":[1,0,0,1,0,0]},
                "slant":{"y_direction":"down","parent":"screen","to_parent":[1,0.25,0,1,0,0]},
                "orphan":{"y_direction":"down","parent":"gone","to_parent":[1,0,0,1,0,0]}
            },
            "nodes":{
                "origin":{"geometry":{"bounds":{"space":"screen","x":-50,"y":-1,"width":3,"height":2}}},
                "caret":{"geometry":{"bounds":{"space":"screen","x":3,"y":2,"width":0,"height":8}}},
                "line":{"geometry":{"bounds":{"space":"screen","x":3,"y":2,"width":1,"height":0}}},
                "point":{"geometry":{"bounds":{"space":"screen","x":3,"y":2,"width":0,"height":0}}},
                "missing":{},
                "negative":{"geometry":{"bounds":{"space":"screen","x":1,"y":1,"width":-2,"height":2}}},
                "cycle":{"geometry":{"bounds":{"space":"a","x":1,"y":1,"width":2,"height":2}}},
                "skew":{"geometry":{"bounds":{"space":"slant","x":1,"y":1,"width":2,"height":2}}},
                "lost":{"geometry":{"bounds":{"space":"orphan","x":1,"y":1,"width":2,"height":2}}},
                "hidden":{"states":{"visible":false},"relations":{
                    "children":{"kind":"children","targets":["origin"]},
                    "candidate":{"kind":"children","evidence":"candidate","targets":["caret"]},
                    "label":{"kind":"labels","targets":["line"]}
                }},
                "broken":{"geometry":{"bounds":{"space":"screen","x":3,"y":2,"width":5,"height":8}}},
                "wide":{"geometry":{"bounds":{"space":"screen","x":1,"y":2,"width":1e308,"height":1e308}}}
            },
            "issues":[{"path":["nodes","broken","geometry","bounds","width"],"state":"partial"}]
        }"#);
        let index = collect_bounds(&capture);
        assert!(index.layout.is_empty());
        assert_eq!(index.excluded[&NodeId(0)].x, -50.);
        let status = &index.status;
        assert!(status[0].inherited && !status[1].inherited && !status[2].inherited);
        assert_eq!(status[1].shape, Shape::ZeroWidth);
        assert_eq!(status[2].shape, Shape::ZeroHeight);
        assert_eq!(status[3].shape, Shape::Point);
        assert_eq!(status[4].shape, Shape::Missing);
        assert_eq!(status[5].shape, Shape::Negative);
        assert_eq!(status[6].conversion, Conversion::Cycle);
        assert_eq!(status[7].conversion, Conversion::Unsupported);
        assert_eq!(status[8].conversion, Conversion::MissingParent);
        assert_eq!(status[9].visibility, Visibility::Hidden);
        assert_eq!(status[10].shape, Shape::Positive);
        assert_eq!(status[10].conversion, Conversion::Restricted);
        assert_eq!(status[11].shape, Shape::Overflow);
    }

    #[test]
    fn geometry_restrictions_use_only_paths_overlapping_bound_or_space_inputs() {
        let issues = json(r#"[
            {"path":["nodes","usable","states","visible"],"state":"unsupported"},
            {"path":["nodes","usable","relations","children"],"state":"unsupported"},
            {"path":["nodes","usable","help"],"state":"unsupported"},
            {"path":["nodes","usable","geometry","center"],"state":"unsupported"},
            {"path":["nodes"],"state":"partial"},
            {"path":["nodes","bad-bounds","geometry","bounds","width"],"state":"error"},
            {"path":["coordinate_spaces","bad-space","unit"],"state":"error"},
            {"path":["coordinate_spaces","desktop","unrelated"],"state":"error"}
        ]"#);
        let restrictions = Restrictions::collect(issues.as_seq().unwrap());
        assert_eq!(restrictions.nodes, HashSet::from(["bad-bounds"]));
        assert!(!restrictions.all_nodes);
        assert!(restrictions.affects_space("bad-space", &["unit"]));
        assert!(!restrictions.affects_space("bad-space", &["owner"]));
        assert!(!restrictions.affects_space("desktop", &["unit", "origin", "owner"]));

        let spaces = json(r#"{"bad-space":{"y_direction":"down"},"desktop":{"y_direction":"down"}}"#);
        let bad = json(r#"{"space":"bad-space","x":1,"y":2,"width":3,"height":4}"#);
        let usable = json(r#"{"space":"desktop","x":1,"y":2,"width":3,"height":4}"#);
        assert!(comparable_box(&bad, &spaces, &restrictions).is_none());
        assert!(comparable_box(&usable, &spaces, &restrictions).is_some());
    }

    #[test]
    fn geometry_restrictions_preserve_short_paths_and_exact_source_tokens() {
        let issues = json(r#"[
            {"path":["nodes","node","states","visible"],"state":"unsupported"},
            {"path":["nodes","Ω-node"],"state":"timeout"},
            {"path":["nodes","node-prefix","geometry"],"state":"partial"},
            {"path":["nodes","node2","geometry","bounds"],"state":"timeout"}
        ]"#);
        let restrictions = Restrictions::collect(issues.as_seq().unwrap());
        assert_eq!(restrictions.nodes, HashSet::from(["Ω-node", "node-prefix", "node2"]));
        assert!(!restrictions.nodes.contains("node"));
        assert!(!restrictions.nodes.contains("Ω-node2"));
        assert!(!restrictions.all);
    }
