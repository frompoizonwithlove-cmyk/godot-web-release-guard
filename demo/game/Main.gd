extends Control
const CONFIG = preload("res://Version.gd")
const VERSION = CONFIG.NUMBER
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
    update_view()

func load_saved() -> void:
    if not OS.has_feature("web"):
        return
    var raw = JavaScriptBridge.get_interface("localStorage").getItem(KEY)
    if raw == null:
        return
    var parser := JSON.new()
    var result := parser.parse(str(raw))
    var parsed = parser.data
    if result != OK or not valid(parsed):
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
    if not corrupt and OS.has_feature("web"):
        JavaScriptBridge.get_interface("localStorage").setItem(KEY, JSON.stringify(state))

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
    label("Synthetic profiles > browser restart > version migration",Vector2(30,105),900,19)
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
        if not corrupt and OS.has_feature("web"):
            JavaScriptBridge.get_interface("localStorage").setItem(KEY, INVALID_FIXTURE)
            update_view()
    )
    label("QA-only example • no personal information",Vector2(40,486),880,17)

func update_view() -> void:
    var data = {"slot": state.slot, "coins": state.profiles[state.slot].coins, "version": VERSION, "corrupt": corrupt}
    if OS.has_feature("web"):
        data.raw_matches_fixture = str(JavaScriptBridge.get_interface("localStorage").getItem(KEY)) == INVALID_FIXTURE
    if corrupt and OS.has_feature("web"):
        data.preserved = str(JavaScriptBridge.get_interface("localStorage").getItem(KEY)) == corrupt_raw
    if VERSION == 2:
        data.badge = state.profiles[state.slot].get("badge")
    if OS.has_feature("web") and not corrupt:
        var raw = JavaScriptBridge.get_interface("localStorage").getItem(KEY)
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
        JavaScriptBridge.eval("window.__rgState="+JSON.stringify(data),true)
