// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

    #[test]
    fn utf16_provider_values_keep_display_positions_and_diagnostic_bytes() {
        let raw = observation();
        let mut wire = WireValues::new(&raw, false).unwrap();
        // Matches AXNativeValueEncoding.string: a repaired preview plus the
        // original little-endian units, including an isolated high surrogate.
        let input = decode_json(br#"{
            "nativeType":"CFString","data":"A\ufffdB","raw":"QQAA2EIA",
            "metadata":[["raw_encoding",{"nativeType":"CFString","data":"utf-16-le"}]]
        }"#).unwrap();
        assert_eq!(
            wire.value(&input, 0),
            Ok(Value::Text("A\u{fffd}B".to_owned()))
        );
        assert_eq!(input.get("raw").and_then(Value::as_str), Some("QQAA2EIA"));
        let bstr = decode_json(br#"{
            "nativeType":"BSTR","data":{"bytes":"QQAA3EIA"},
            "metadata":[["string_encoding",{"nativeType":"BSTR","data":"utf-16le"}]]
        }"#).unwrap();
        assert_eq!(wire.value(&bstr, 0), Ok(Value::Text("A\u{fffd}B".to_owned())));
        let paired = decode_json(br#"{
            "nativeType":"CFString","data":"preview","raw":"PdgA3g==",
            "metadata":[["raw_encoding",{"nativeType":"CFString","data":"utf-16-le"}]]
        }"#).unwrap();
        assert_eq!(wire.value(&paired, 0), Ok(Value::Text("😀".to_owned())));
        assert_eq!(
            decode_utf16(&[b'A']),
            Err(WireError::Invalid("driver observation: invalid UTF-16 bytes"))
        );
    }

    #[test]
    fn query_read_allocates_only_its_final_fields_and_keeps_provider_order() {
        let raw = observation();
        let mut wire = WireValues::new(&raw, false).unwrap();
        let batch = decode_json(br#"{
            "details":[["batch_owner",{"metadataValue":0}],["batch_index",{"metadataValue":1}]]
        }"#).unwrap();
        let before = wire.remaining;
        let query = wire.read_info(Some(&batch), true).unwrap();
        assert_eq!(query.as_ref(), &decode_json(br#"{"details":{},"issues":[]}"#).unwrap());
        assert!(matches!(query, Cow::Borrowed(_)));
        let Value::Map(fields) = query.as_ref() else { unreachable!() };
        assert_eq!(fields.capacity(), fields.len());
        assert_eq!(wire.remaining, before - 2);
        let inverse = decode_json(br#"{"issues":[]}"#).unwrap();
        let expected = decode_json(br#"{"issues":[],"details":{}}"#).unwrap();
        assert_eq!(wire.read_info(Some(&inverse), true).as_deref(), Ok(&expected));
        let read = decode_json(br#"{
            "issues":[{"reason":"timeout","nativeStatus":{"metadataValue":1}}],
            "cached":false,"details":[["source",{"metadataValue":1}]],"complete":false
        }"#).unwrap();
        let expected = decode_json(br#"{
            "issues":[{"reason":"timeout","nativeStatus":2}],"cached":false,"details":{"source":2},"complete":false
        }"#).unwrap();
        assert_eq!(wire.read_info(Some(&read), true).as_deref(), Ok(&expected));
        assert_eq!(wire.read_info(Some(&read), false).as_deref(), Ok(&expected));
    }

    #[test]
    fn pooled_query_borrows_the_checked_property_but_charges_every_reference() {
        let mut raw = observation();
        *raw.get_mut("platform").unwrap() = Value::Text("windows".into());
        let entry = decode_json(br#"{
            "key":["windows.uia","Value.Value"],
            "value":{"nativeType":"BSTR","data":"Sample"},
            "read":{"complete":true}
        }"#).unwrap();
        let Value::Map(fields) = &mut raw else { unreachable!() };
        fields.push(("propertyPool".into(), Value::Seq(vec![entry])));
        let slot = decode_json(br#"{"property":0}"#).unwrap();
        let mut wire = WireValues::new(&raw, false).unwrap();
        let original = wire.property_pool[0].1.key.as_str().unwrap().as_ptr();
        let budget = wire.property_pool[0].2;
        wire.metadata_expansion_remaining = budget;
        let query = wire.property(&slot, true).unwrap();
        assert_eq!(query.key.as_str().unwrap().as_ptr(), original);
        assert_eq!(query.value.as_str(), Some("Sample"));
        assert_eq!(wire.metadata_expansion_remaining, 0);
        assert!(matches!(
            wire.property(&slot, true), Err(WireError::Unsupported("property expansion limit"))
        ));
    }

    #[test]
    fn property_borrows_checked_read_metadata_with_per_reference_cost() {
        let mut raw = observation();
        let reads = decode_json(br#"[{
            "api":"sample","complete":true,"details":[["total",{"metadataValue":1}]]
        }]"#).unwrap();
        let Value::Map(fields) = &mut raw else { unreachable!() };
        fields.push(("readMetadata".into(), reads));
        let slot = decode_json(br#"{
            "key":["macos.ax","AXTitle"],"value":{"nativeType":"CFString","data":"A"},"read":{"metadataRead":0}
        }"#).unwrap();
        let mut wire = WireValues::new(&raw, false).unwrap();
        let entry = &wire.metadata_reads[0];
        let api = entry.value.get("api").and_then(Value::as_str).unwrap().as_ptr();
        wire.metadata_expansion_remaining = entry.owned_size;
        let property = wire.property(&slot, true).unwrap();
        assert_eq!(property.read.get("api").and_then(Value::as_str).unwrap().as_ptr(), api);
        assert_eq!(property.read.get("details").unwrap().get("total"), Some(&Value::Int(2)));
        assert_eq!(wire.metadata_expansion_remaining, 0);
        assert!(matches!(
            wire.property(&slot, true), Err(WireError::Unsupported("metadata expansion limit"))
        ));
    }

    #[test]
    fn repeated_field_issues_share_only_the_query_and_charge_each_status() {
        let raw = observation();
        let mut wire = WireValues::new(&raw, false).unwrap();
        let batch = decode_json(br#"{
            "complete":false,
            "details":[["batch_owner",{"metadataValue":0}],["batch_index",{"metadataValue":1}]],
            "issues":[{"detail":"AXError","nativeStatus":{"metadataValue":1},"reason":"unsupported"}]
        }"#).unwrap();
        let cost = wire.metadata_values[1].owned_size;
        let before = wire.remaining;
        wire.metadata_expansion_remaining = 2 * cost;
        let expected = wire.read_info(Some(&batch), true).unwrap().into_owned();
        let again = wire.read_info(Some(&batch), true).unwrap();
        assert_eq!(again.as_ref(), &expected);
        assert!(matches!(again, Cow::Borrowed(_)));
        assert_eq!(wire.remaining, before - 6);
        assert_eq!(wire.metadata_expansion_remaining, 0);
        assert!(matches!(wire.read_info(Some(&batch), true), Err(WireError::Unsupported("metadata expansion limit"))));
        wire.metadata_expansion_remaining = METADATA_EXPANSION_LIMIT;
        let full = wire.read_info(Some(&batch), false).unwrap();
        assert_eq!(full.get("details").unwrap().get("batch_index"), Some(&Value::Int(2)));
        let mut other = batch.clone();
        *other.get_mut("issues").unwrap() = decode_json(br#"[{
            "detail":"other","nativeStatus":{"metadataValue":1},"reason":"unsupported"
        }]"#).unwrap();
        assert_ne!(wire.read_info(Some(&other), true).unwrap().as_ref(), &expected);
        *other.get_mut("issues").unwrap() = decode_json(br#"[{
            "detail":"AXError","nativeStatus":{"metadataValue":1,"unexpected":true},"reason":"unsupported"
        }]"#).unwrap();
        assert_eq!(wire.read_info(Some(&other), true), Err(RECORD_ERROR));
        let mut bad = batch;
        *bad.get_mut("details").unwrap() = decode_json(br#"[["batch_owner",{"metadataValue":2}],
            ["batch_index",{"metadataValue":1}]]"#).unwrap();
        assert!(matches!(wire.read_info(Some(&bad), true), Err(WireError::Invalid(_))));
    }

    #[test]
    fn query_issue_reuse_keeps_read_order_and_skips_large_diagnostics() {
        let mut raw = observation();
        let issue = decode_json(br#"{
            "complete":false,"issues":[{"detail":"missing","nativeStatus":{"metadataValue":1},"reason":"unsupported"}]
        }"#).unwrap();
        let mut ordinary = WireValues::new(&raw, false).unwrap();
        let plain = ordinary.read_info(Some(&issue), true).unwrap().into_owned();
        assert!(matches!(ordinary.read_info(Some(&issue), true), Ok(Cow::Borrowed(_))));
        let Value::Map(mut members) = issue.clone() else { panic!() };
        members.insert(1, ("details".to_owned(), Value::Seq(Vec::new())));
        let explicit = Value::Map(members);
        let with_details = ordinary.read_info(Some(&explicit), true).unwrap().into_owned();
        assert_ne!(plain, with_details);
        assert_eq!(ordinary.read_info(Some(&explicit), false).as_deref(), Ok(&with_details));
        let Value::Seq(entries) = raw.get_mut("metadataValues").unwrap() else { panic!() };
        entries[1] = map([("data", Value::Text("x".repeat(64 * 1024))), ("nativeType", Value::Text("CFString".into()))]);
        let mut large = WireValues::new(&raw, false).unwrap();
        let full = large.read_info(Some(&issue), false).unwrap().into_owned();
        for _ in 0..2 {
            let actual = large.read_info(Some(&issue), true).unwrap();
            assert_eq!(actual.as_ref(), &full);
            assert!(matches!(actual, Cow::Owned(_)));
        }
    }
