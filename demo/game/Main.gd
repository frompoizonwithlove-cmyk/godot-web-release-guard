extends Control
const CONFIG = preload("res://Version.gd")
const VERSION = CONFIG.NUMBER
const NATIVE = CONFIG.NATIVE
const SAVE_PATH = "user://release-guard-synthetic.json"
const KEY = "release-guard-synthetic-demo-v1"
const INVALID_FIXTURE = "{synthetic-invalid"
var state: Dictionary = {}
var corrupt := false
var corrupt_raw := ""
var display: Label
var add_button: Button
var switch_button: Button

func _ready() -> void:
    state = {"schema": VERSION, "slot": "A", "profiles": {"A": {"coins": 0}, "B": {"coins": 0}}}
    if VERSION == 2:
        for slot in ["A", "B"]:
            state.profiles[slot]["badge"] = "new"
    load_saved()
    build_ui()
    if OS.has_feature("web"):
        # This is a QA fixture and is never part of a production game.
        JavaScriptBridge.eval("window.__releaseGuard = {snapshot:()=>window.__rgState,targets:()=>{const r=document.querySelector('canvas').getBoundingClientRect();const scaleX=r.width/960,scaleY=r.height/540;return {add:[r.x+360*scaleX,r.y+375*scaleY],switch:[r.x+600*scaleX,r.y+375*scaleY],damage:[r.x+480*scaleX,r.y+452*scaleY]}}}", true)
        if NATIVE:
            install_durability_probe()
    update_view()

func install_durability_probe() -> void:
    # QA-only read-only probe for Godot 4.8's Emscripten IDBFS.
    # FileAccess is the only writer. A restart verifies the real restore path.
    JavaScriptBridge.eval("""
    window.__rgCheckDurable = (path, expected) => {
        const generation = window.__rgState;
        if (expected === null) return;
        let remaining = 70;
        const read = () => {
            if (window.__rgState !== generation || remaining-- <= 0) return;
            let request;
            try { request = indexedDB.open('/userfs'); } catch (_) { return; }
            request.onupgradeneeded = () => request.transaction.abort();
            request.onerror = () => setTimeout(read, 100);
            request.onsuccess = () => {
                const db = request.result;
                if (!db.objectStoreNames.contains('FILE_DATA')) { db.close(); return; }
                let match = false;
                const transaction = db.transaction('FILE_DATA', 'readonly');
                const lookup = transaction.objectStore('FILE_DATA').get(path);
                lookup.onsuccess = () => {
                    const bytes = lookup.result?.contents;
                    if (bytes) match = new TextDecoder().decode(bytes) === expected;
                };
                transaction.oncomplete = () => {
                    db.close();
                    if (window.__rgState !== generation) return;
                    if (match) generation.durable = true;
                    else setTimeout(read, 100);
                };
                transaction.onabort = () => db.close();
            };
        };
        read();
    };
    """, true)

func read_raw() -> Variant:
    if NATIVE:
        if not FileAccess.file_exists(SAVE_PATH):
            return null
        var file = FileAccess.open(SAVE_PATH, FileAccess.READ)
        if file == null:
            push_error("Could not read synthetic save")
            return null
        var raw = file.get_as_text()
        file.close()
        return raw
    return JavaScriptBridge.get_interface("localStorage").getItem(KEY)

func write_raw(raw: String) -> void:
    if NATIVE:
        var file = FileAccess.open(SAVE_PATH, FileAccess.WRITE)
        if file == null:
            push_error("Could not open synthetic save for writing")
            return
        file.store_string(raw)
        file.flush()
        if file.get_error() != OK:
            push_error("Synthetic save write failed")
        file.close()
    else:
        JavaScriptBridge.get_interface("localStorage").setItem(KEY, raw)

func load_saved() -> void:
    if not OS.has_feature("web") and not NATIVE:
        return
    var raw = read_raw()
    if raw == null:
        return
    var parser := JSON.new()
    var result := parser.parse(str(raw))
    var parsed = parser.data
    if result != OK or not valid(parsed):
        # Deliberately broken synthetic QA export only: simulate an update overwriting invalid bytes.
        if CONFIG.RESET_CORRUPT_FOR_TEST:
            persist()
            return
        corrupt = true
        corrupt_raw = str(raw)
        return
    state = parsed
    if int(state.schema) == 1 and VERSION == 2 and CONFIG.MIGRATE:
        state.schema = 2
        for slot in ["A", "B"]:
            state.profiles[slot]["badge"] = "new"
        persist()

func valid(value: Variant) -> bool:
    if not value is Dictionary or not value.get("slot") in ["A", "B"]:
        return false
    var schema = value.get("schema")
    if not (schema is int or schema is float) or not is_finite(float(schema)) or schema != floor(schema) or not int(schema) in [1, 2] or int(schema) > VERSION:
        return false
    var profiles = value.get("profiles")
    if not profiles is Dictionary or profiles.size() != 2:
        return false
    for slot in ["A", "B"]:
        if not profiles.has(slot) or not profiles[slot] is Dictionary:
            return false
        var coins = profiles[slot].get("coins")
        if not (coins is int or coins is float) or coins < 0 or coins > 99999 or coins != floor(coins):
            return false
        if schema == 2 and profiles[slot].get("badge") != "new":
            return false
    return true

func persist() -> void:
    if not corrupt and (OS.has_feature("web") or NATIVE):
        write_raw(JSON.stringify(state))

func label(text: String, at: Vector2, width: float, size: int) -> Label:
    var node := Label.new()
    node.position = at
    node.size = Vector2(width,60)
    node.text = text
    node.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    node.add_theme_font_size_override("font_size",size)
    add_child(node)
    return node

func build_ui() -> void:
    label("RELEASE GUARD  /  DEMO", Vector2(30,40),900,30)
    label("Native FileAccess / user:// / IndexedDB" if NATIVE else "Synthetic profiles > browser restart > version migration",Vector2(30,105),900,19)
    display = label("",Vector2(20,190),920,44)
    add_button = Button.new()
    add_button.text = "+ 1 coin"
    add_button.position = Vector2(255,340)
    add_button.size = Vector2(210,70)
    add_child(add_button)
    add_button.pressed.connect(func():
        if corrupt:
            return
        state.profiles[state.slot].coins = int(state.profiles[state.slot].coins)+1
        persist()
        update_view()
    )
    switch_button = Button.new()
    switch_button.text = "Switch profile"
    switch_button.position = Vector2(495,340)
    switch_button.size = Vector2(210,70)
    add_child(switch_button)
    switch_button.pressed.connect(func():
        if corrupt:
            return
        state.slot = "B" if state.slot=="A" else "A"
        persist()
        update_view()
    )
    var damage := Button.new()
    damage.text = "QA: damage synthetic save"
    damage.position = Vector2(365,430)
    damage.size = Vector2(230,44)
    add_child(damage)
    damage.pressed.connect(func():
        if not corrupt and (OS.has_feature("web") or NATIVE):
            write_raw(INVALID_FIXTURE)
            update_view()
    )
    label("QA-only example • no personal information",Vector2(40,486),880,17)

func update_view() -> void:
    var data = {"slot": state.slot, "coins": state.profiles[state.slot].coins, "version": VERSION, "corrupt": corrupt}
    if OS.has_feature("web"):
        data.raw_matches_fixture = str(read_raw()) == INVALID_FIXTURE
    if corrupt and OS.has_feature("web"):
        data.preserved = str(read_raw()) == corrupt_raw
    if VERSION == 2:
        data.badge = state.profiles[state.slot].get("badge")
    if OS.has_feature("web") and not corrupt:
        var raw = read_raw()
        if raw != null:
            var reader := JSON.new()
            if reader.parse(str(raw)) == OK and reader.data is Dictionary:
                var saved: Dictionary = reader.data
                data.saved_schema = saved.get("schema")
                var profiles: Dictionary = saved.get("profiles", {})
                for slot in ["A", "B"]:
                    var profile: Dictionary = profiles.get(slot, {})
                    data["saved_" + slot.to_lower() + "_badge"] = profile.get("badge")
                    data["saved_" + slot.to_lower() + "_coins"] = profile.get("coins")
    display.text = "Invalid save — no write" if corrupt else "Profile %s   •   %s coins   •   Version %s" % [data.slot, int(data.coins), VERSION]
    add_button.disabled = corrupt
    switch_button.disabled = corrupt
    if OS.has_feature("web"):
        if NATIVE:
            data.storage = "user://"
            data.persistent_fs = OS.is_userfs_persistent()
            data.durable = false
        JavaScriptBridge.eval("window.__rgState="+JSON.stringify(data),true)
        if NATIVE:
            var path = OS.get_user_data_dir().path_join(SAVE_PATH.get_file())
            JavaScriptBridge.eval("window.__rgCheckDurable("+JSON.stringify(path)+","+JSON.stringify(read_raw())+")",true)
