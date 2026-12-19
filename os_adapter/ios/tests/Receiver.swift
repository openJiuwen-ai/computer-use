// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import UIKit

private final class TouchWindow: UIWindow {
    var began: ((UIView) -> Void)?

    override func sendEvent(_ event: UIEvent) {
        if let touch = event.allTouches?.first, touch.phase == .began, let view = touch.view {
            began?(view)
        }
        super.sendEvent(event)
    }
}

private final class TouchPad: UIView {
    let report = UILabel()
    var down = 0, up = 0, peak = 0, contacts = 0
    var first = 0.0, overlap = 0.0
    var turn = false
    var lastUp = 0.0, gap = 0.0

    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent?) {
        if contacts == 0 {
            first = ProcessInfo.processInfo.systemUptime
            if lastUp > 0 { gap = first - lastUp }
        }
        contacts += touches.count
        down += touches.count
        if contacts == 2 { overlap = ProcessInfo.processInfo.systemUptime }
        peak = max(peak, contacts)
    }

    override func touchesMoved(_ touches: Set<UITouch>, with event: UIEvent?) {
        for finger in touches {
            let point = finger.location(in: window)
            if point.x > 260 && point.y < 290 { turn = true }
        }
    }

    override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent?) {
        let now = ProcessInfo.processInfo.systemUptime
        if contacts == 2 { overlap = now - overlap }
        contacts -= touches.count
        if contacts == 0 { lastUp = now }
        up += touches.count
        let ms = Int((now-first)*1000)
        report.text = "D\(down) U\(up) P\(peak) T\(turn ? 1 : 0) M\(ms) S\(Int(overlap*1000)) G\(Int(gap*1000))"
    }

    override func touchesCancelled(_ touches: Set<UITouch>, with event: UIEvent?) {
        report.text = "cancelled"
    }
}

// Single-window input oracle. Only application callbacks update the status label.
@main final class Receiver: UIResponder, UIApplicationDelegate, UITableViewDataSource, UIPickerViewDataSource, UIPickerViewDelegate {
    var window: UIWindow?
    let root = UIViewController()
    let status = UILabel()

    func numberOfComponents(in pickerView: UIPickerView) -> Int { 1 }
    func pickerView(_ pickerView: UIPickerView, numberOfRowsInComponent component: Int) -> Int { 3 }
    func pickerView(_ pickerView: UIPickerView, titleForRow row: Int, forComponent component: Int) -> String? {
        ["Amber", "Green", "Violet"][row]
    }

    let record = UITableViewCell(style: .default, reuseIdentifier: "record")

    func tableView(_ tableView: UITableView, numberOfRowsInSection section: Int) -> Int { 1 }
    func tableView(_ tableView: UITableView, cellForRowAt indexPath: IndexPath) -> UITableViewCell { record }

    func showRecords() {
        root.view.subviews.forEach { $0.removeFromSuperview() }
        let list = UITableView(frame: CGRect(x: 20, y: 240, width: 330, height: 180))
        list.rowHeight = 86
        list.dataSource = self
        record.accessibilityIdentifier = "record-a"
        let select = UIButton(type: .system)
        select.frame = CGRect(x: 60, y: 15, width: 190, height: 48)
        select.setTitle("Pick this row", for: .normal)
        select.addAction(UIAction { _ in
            self.status.text = "Chose " + (self.record.accessibilityIdentifier ?? "?")
        }, for: .touchUpInside)
        record.contentView.addSubview(select)
        root.view.addSubview(list)
        root.view.addSubview(status)
        button("Rebind", 460) { _ in
            self.record.accessibilityIdentifier = "record-b"
            self.status.text = "Ready for B"
        }
        button("Shift row", 520) { _ in
            list.frame.origin.y = 135
            self.status.text = "Row moved"
        }
    }

    func showPicker() {
        let picker = UIPickerView(frame: CGRect(x: 0, y: 215, width: 360, height: 216))
        picker.backgroundColor = .systemBackground
        picker.dataSource = self
        picker.delegate = self
        (window as? TouchWindow)?.began = { view in
            if view.isDescendant(of: picker) { self.status.text = "wheel tapped" }
        }
        root.view.addSubview(picker)
        // Sharing part of the column's frame does not make this button its recipient.
        button("Neighbor", 368) { _ in self.status.text = "neighbor tapped" }
        button("Cover wheel", 115) { _ in
            self.status.text = "wheel covered"
            self.button("Amber", 301) { _ in self.status.text = "wrong tap" }
        }
    }

    func showTimeWheel() {
        root.view.subviews.forEach { $0.removeFromSuperview() }
        root.view.addSubview(status)
        let wheel = UIDatePicker(frame: CGRect(x: 0, y: 240, width: 360, height: 216))
        wheel.datePickerMode = .time
        wheel.preferredDatePickerStyle = .wheels
        wheel.locale = Locale(identifier: "en_GB")
        wheel.timeZone = TimeZone(secondsFromGMT: 0)
        wheel.minuteInterval = 5
        wheel.setDate(Date(timeIntervalSince1970: 12 * 3600 + 300), animated: false)
        status.text = "Minute 5"
        wheel.addAction(UIAction { event in
            let current = event.sender as! UIDatePicker
            self.status.text = "Minute \((Int(current.date.timeIntervalSince1970) / 60) % 60)"
        }, for: .valueChanged)
        root.view.addSubview(wheel)
    }

    func button(_ name: String, _ y: Int, _ action: @escaping (UIButton) -> Void) {
        let b = UIButton(type: .system)
        b.setTitle(name, for: .normal)
        b.frame = CGRect(x: 30, y: y, width: 300, height: 44)
        b.backgroundColor = .systemGray5
        b.addAction(UIAction { action($0.sender as! UIButton) }, for: .touchUpInside)
        root.view.addSubview(b)
    }

    @discardableResult func field(_ name: String, _ y: Int, _ value: String) -> UITextField {
        let f = UITextField(frame: CGRect(x: 30, y: y, width: 300, height: 44))
        f.accessibilityIdentifier = name
        f.borderStyle = .roundedRect
        f.text = value
        f.autocorrectionType = .no
        f.addAction(UIAction { [weak self] _ in self?.status.text = "edited " + name }, for: .editingChanged)
        root.view.addSubview(f)
        return f
    }

    func application(_ app: UIApplication, didFinishLaunchingWithOptions options: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        window = TouchWindow(frame: UIScreen.main.bounds)
        window?.rootViewController = root
        root.view.backgroundColor = .systemBackground
        status.frame = CGRect(x: 30, y: 70, width: 300, height: 40)
        status.accessibilityIdentifier = "result"
        status.text = "ready"
        root.view.addSubview(status)
        button("Original", 115) { _ in self.status.text = "original tapped" }
        // The leading edge is unavailable, but the native tap point still belongs to Original.
        let edge = UIView(frame: CGRect(x: 30, y: 115, width: 40, height: 44))
        edge.backgroundColor = .systemGray
        root.view.addSubview(edge)
        button("Show", 165) { _ in
            self.status.text = "shown"
            self.button("Cover", 115) { b in
                self.status.text = "cover tapped"
                b.removeFromSuperview()
            }
            self.field("Top", 225, "EXTRA")
        }
        field("Back", 225, "BASE")
        let other = field("Other", 275, "OTHER")
        let redirect = field("Redirect", 325, "STAY")
        redirect.addAction(UIAction { _ in other.becomeFirstResponder() }, for: .editingDidBegin)
        let delayed = field("Delayed", 375, "BEFORE")
        var waiting = true
        delayed.addAction(UIAction { _ in
            guard waiting else { return }
            waiting = false
            other.becomeFirstResponder()
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.55) { delayed.becomeFirstResponder() }
        }, for: .editingDidBegin)
        var opens = 0
        button("Open form", 425) { sender in
            opens += 1
            // Count the touch separately from the transition it begins.
            UIView.animate(withDuration: 1.1, animations: {
                sender.frame.origin.x += 10
            }, completion: { _ in self.status.text = "opened \(opens)" })
        }
        button("Open picker", 475) { _ in self.showPicker() }
        button("Animate", 525) { sender in
            self.status.text = "animating"
            UIView.animate(withDuration: 4, delay: 0, options: [.autoreverse, .repeat, .allowUserInteraction]) {
                sender.frame.origin.x += 10
            }
        }
        button("Time lab", 675) { _ in self.showTimeWheel() }
        button("List lab", 625) { _ in self.showRecords() }
        button("Touch lab", 575) { _ in
            self.root.view.subviews.forEach { $0.removeFromSuperview() }
            let pad = TouchPad(frame: CGRect(x: 16, y: 130, width: 340, height: 440))
            pad.isMultipleTouchEnabled = true
            pad.backgroundColor = .systemGreen
            pad.isAccessibilityElement = true
            pad.accessibilityIdentifier = "pad"
            pad.accessibilityLabel = "Touch pad"
            self.root.view.addSubview(pad)
            pad.report.frame = CGRect(x: 15, y: 80, width: 350, height: 44)
            pad.report.font = .systemFont(ofSize: 14)
            pad.report.accessibilityIdentifier = "trace"
            pad.report.text = "waiting"
            self.root.view.addSubview(pad.report)
            let list = UIScrollView(frame: CGRect(x: 20, y: 590, width: 335, height: 180))
            list.accessibilityIdentifier = "list"
            for i in 0..<30 {
                let label = UILabel(frame: CGRect(x: 0, y: 30*i, width: 335, height: 30))
                label.text = "Item \(i)"
                list.addSubview(label)
            }
            list.contentSize = CGSize(width: 335, height: 900)
            self.root.view.addSubview(list)
        }
        window?.makeKeyAndVisible()
        return true
    }
}
