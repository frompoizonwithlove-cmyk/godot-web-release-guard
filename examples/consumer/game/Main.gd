extends Control
const QA = preload("res://ReleaseGuardAdapter.gd")
const VERSION = preload("res://Version.gd").NUMBER
const SAVE_KEY = "release-guard-consumer-synthetic-coins"
var adapter = QA.new()
var coins := 0
var count_label: Label
var collect: Button

func _ready() -> void:
    if OS.has_feature("web"):
        var raw = JavaScriptBridge.get_interface("localStorage").getItem(SAVE_KEY)
        if raw != null:
            coins = int(raw)
    var title = Label.new()
    title.text = "Consumer example • release %d" % VERSION
    title.position = Vector2(30,40)
    title.add_theme_font_size_override("font_size",32)
    add_child(title)
    count_label = Label.new()
    count_label.position = Vector2(30,120)
    count_label.add_theme_font_size_override("font_size",29)
    add_child(count_label)
    collect = Button.new()
    collect.text = "Collect a coin"
    collect.position = Vector2(170,300) if VERSION == 1 else Vector2(630,210)
    collect.size = Vector2(180,80)
    add_child(collect)
    collect.pressed.connect(func():
        coins += 1
        if OS.has_feature("web"):
            JavaScriptBridge.get_interface("localStorage").setItem(SAVE_KEY,str(coins))
        update_label()
    )
    update_label()
    if QA.enabled() and not adapter.install(snapshot, {"collect":collect}):
        push_error("Consumer adapter was not installed")
    # Synthetic demo readiness signal only, not a QA snapshot or control bridge.
    if OS.has_feature("web"):
        JavaScriptBridge.eval("document.documentElement.dataset.consumerReady = '1'",true)

func update_label() -> void:
    count_label.text = "Coins: %d" % coins

func snapshot() -> Dictionary:
    return {"coins":coins,"version":VERSION,"adapter_fixture":true}

func _exit_tree() -> void:
    adapter.uninstall()
