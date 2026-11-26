import AppKit
import ServiceManagement

final class UsageApp: NSObject, NSApplicationDelegate {
    private var item: NSStatusItem!
    private var timer: Timer?
    private var busy = false
    private var report: [String: Any]?
    private var errorMessage: String?
    private var updated: Date?
    private let defaults = UserDefaults.standard
    private var discount: Double { defaults.object(forKey: "discount") as? Double ?? 30 }
    private var creditPrice: Double { defaults.object(forKey: "creditPrice") as? Double ?? 0.04 }
    private var speed: String { defaults.string(forKey: "speed") ?? "standard" }

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.accessory)
        item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        if let path = Bundle.main.path(forResource: "OpenAI", ofType: "png"),
           let icon = NSImage(contentsOfFile: path) {
            icon.size = NSSize(width: 16, height: 16)
            icon.isTemplate = true
            item.button?.image = icon
            item.button?.imagePosition = .imageLeading
        }
        item.button?.title = " …"
        rebuildMenu()
        refresh()
        timer = Timer.scheduledTimer(withTimeInterval: 60, repeats: true) { [weak self] _ in
            self?.refresh()
        }
    }

    private func number(_ value: Double, digits: Int = 0) -> String {
        let formatter = NumberFormatter()
        formatter.numberStyle = .decimal
        formatter.minimumFractionDigits = digits
        formatter.maximumFractionDigits = digits
        return formatter.string(from: NSNumber(value: value)) ?? String(value)
    }

    @discardableResult
    private func add(_ menu: NSMenu, _ title: String, _ action: Selector? = nil) -> NSMenuItem {
        let entry = NSMenuItem(title: title, action: action, keyEquivalent: "")
        entry.target = self
        menu.addItem(entry)
        return entry
    }

    private func rebuildMenu() {
        let menu = NSMenu()
        if let data = report {
            let credits = data["credits"] as? Double ?? 0
            let usd = data["estimated_usd"] as? Double ?? 0
            let partial = data["partial"] as? Bool ?? false
            let mark = partial ? "+" : ""
            item.button?.title = " ~$\(number(usd))\(mark) · \(number(credits))\(mark) cr"
            add(menu, "\(data["month"] as? String ?? "This month") · local estimate")
            add(menu, "~$\(number(usd))\(mark) · \(number(credits, digits: 1)) credits\(mark)")
            let listUSD = data["list_usd"] as? Double ?? 0
            add(menu, "$\(number(listUSD, digits: 2)) guideline − \(number(discount))%")
            add(menu, "List guideline: $\(number(creditPrice, digits: 4))/credit")
            menu.addItem(.separator())
            if let models = data["models"] as? [String: [String: Any]] {
                for name in models.keys.sorted() {
                    let amount = models[name]?["credits"] as? Double ?? 0
                    add(menu, "\(name): \(number(amount, digits: 1)) cr")
                }
            }
            let scope = data["account_scope"] as? String ?? "unknown"
            add(menu, "Workspace from latest local session: \(scope)")
            let assumptions = data["assumed_speed_responses"] as? Int ?? 0
            if assumptions > 0 { add(menu, "\(number(Double(assumptions))) responses assume \(speed) speed") }
            if partial { add(menu, "Partial: some models or records could not be priced") }
            add(menu, "Excludes other devices, cloud-only work and tool charges")
            add(menu, "Rate card: \(data["rate_card_date"] as? String ?? "unknown") · UTC month")
            item.button?.toolTip = "Monthly estimate from local Codex logs. USD uses your list-price guideline minus \(number(discount))%."
        } else {
            add(menu, "Codex usage estimate")
        }
        if let message = errorMessage {
            item.button?.title = report == nil ? " !" : " ⚠ stale"
            item.button?.toolTip = message
            add(menu, String(message.prefix(120)))
        }
        if let date = updated {
            let formatter = DateFormatter()
            formatter.timeStyle = .short
            add(menu, "Updated \(formatter.string(from: date)) · refreshes every minute")
        }
        menu.addItem(.separator())
        add(menu, "Refresh now", #selector(refreshClicked))
        add(menu, "Pricing assumptions…", #selector(changePricing))
        let speeds = NSMenu()
        for name in ["standard", "fast", "ultrafast"] {
            let entry = add(speeds, name.capitalized, #selector(changeSpeed(_:)))
            entry.representedObject = name
            entry.state = speed == name ? .on : .off
        }
        let speedItem = add(menu, "Assume speed when missing from logs")
        speedItem.submenu = speeds
        let login = add(menu, "Start at login", #selector(toggleLogin))
        login.state = SMAppService.mainApp.status == .enabled ? .on : .off
        add(menu, "Open Codex pricing", #selector(openPricing))
        add(menu, "Copy report", #selector(copyReport))
        menu.addItem(.separator())
        add(menu, "Quit Codex Usage", #selector(quit))
        item.menu = menu
    }

    private func refresh() {
        guard !busy else { return }
        busy = true
        let resources = Bundle.main.resourceURL!
        let interpreter = Bundle.main.object(forInfoDictionaryKey: "UsagePython") as? String ?? "/usr/bin/python3"
        let arguments = [resources.appendingPathComponent("codex_usage.py").path, "--json",
                         "--discount", String(discount), "--list-credit-usd", String(creditPrice),
                         "--assumed-speed", speed]
        DispatchQueue.global(qos: .utility).async { [weak self] in
            let process = Process()
            let output = Pipe()
            let errors = Pipe()
            process.executableURL = URL(fileURLWithPath: interpreter)
            process.arguments = arguments
            process.standardOutput = output
            process.standardError = errors
            var environment = ProcessInfo.processInfo.environment
            // The GUI always follows the latest local workspace, not the shell that launched it.
            environment.removeValue(forKey: "CODEX_THREAD_ID")
            process.environment = environment
            var result: [String: Any]?
            var failure: String?
            do {
                try process.run()
                DispatchQueue.global().asyncAfter(deadline: .now() + 45) {
                    if process.isRunning { process.terminate() }
                }
                let data = output.fileHandleForReading.readDataToEndOfFile()
                let errorData = errors.fileHandleForReading.readDataToEndOfFile()
                process.waitUntilExit()
                if process.terminationStatus == 0 {
                    result = try JSONSerialization.jsonObject(with: data) as? [String: Any]
                    if result == nil { failure = "Invalid usage report" }
                } else {
                    failure = String(data: errorData, encoding: .utf8) ?? "Usage refresh failed"
                }
            } catch { failure = error.localizedDescription }
            let finalResult = result
            let finalFailure = failure
            DispatchQueue.main.async {
                guard let self = self else { return }
                self.busy = false
                self.errorMessage = finalFailure
                if let data = finalResult { self.report = data; self.updated = Date() }
                self.rebuildMenu()
                if CommandLine.arguments.contains("--smoke-test") {
                    print(self.item.button?.title ?? "missing title")
                    let hasIcon = self.item.button?.image?.isTemplate == true
                    print("GPT template icon: \(hasIcon)")
                    print("Menu items: \(self.item.menu?.items.count ?? 0)")
                    if let error = finalFailure { fputs(error + "\n", stderr) }
                    exit(finalFailure == nil && hasIcon ? 0 : 1)
                }
            }
        }
    }

    @objc private func refreshClicked() { refresh() }
    @objc private func quit() { NSApp.terminate(nil) }
    @objc private func openPricing() {
        NSWorkspace.shared.open(URL(string: "https://learn.chatgpt.com/docs/pricing")!)
    }
    @objc private func copyReport() {
        guard let data = report,
              let encoded = try? JSONSerialization.data(withJSONObject: data, options: [.prettyPrinted, .sortedKeys]),
              let text = String(data: encoded, encoding: .utf8) else { return }
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(text, forType: .string)
    }
    @objc private func changeSpeed(_ sender: NSMenuItem) {
        defaults.set(sender.representedObject as? String, forKey: "speed")
        refresh()
    }
    @objc private func toggleLogin() {
        do {
            if SMAppService.mainApp.status == .enabled { try SMAppService.mainApp.unregister() }
            else { try SMAppService.mainApp.register() }
        } catch {
            errorMessage = error.localizedDescription
        }
        rebuildMenu()
    }
    @objc private func changePricing() {
        let alert = NSAlert()
        alert.messageText = "Pricing assumptions"
        alert.informativeText = "Dollar amounts are a guideline, not your invoice. The default list conversion ($0.04/credit) is an editable assumption. Discount means percent OFF that list guideline."
        let stack = NSStackView()
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 6
        let price = NSTextField(string: String(creditPrice))
        let off = NSTextField(string: String(discount))
        stack.addArrangedSubview(NSTextField(labelWithString: "List USD per credit"))
        stack.addArrangedSubview(price)
        stack.addArrangedSubview(NSTextField(labelWithString: "Discount percent (30 means pay 70%)"))
        stack.addArrangedSubview(off)
        stack.frame = NSRect(x: 0, y: 0, width: 310, height: 110)
        alert.accessoryView = stack
        alert.addButton(withTitle: "Save")
        alert.addButton(withTitle: "Cancel")
        NSApp.activate(ignoringOtherApps: true)
        if alert.runModal() == .alertFirstButtonReturn {
            guard let p = Double(price.stringValue), p.isFinite, p > 0,
                  let d = Double(off.stringValue), d.isFinite, (0...100).contains(d) else {
                errorMessage = "Enter a positive credit price and a discount from 0 to 100."
                rebuildMenu()
                return
            }
            defaults.set(p, forKey: "creditPrice")
            defaults.set(d, forKey: "discount")
            refresh()
        }
    }
}

let app = NSApplication.shared
let delegate = UsageApp()
app.delegate = delegate
app.run()
