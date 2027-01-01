extends SceneTree
func _initialize():
    var main = load("res://Main.gd").new()
    var valid_v1 = JSON.parse_string('{"schema":1,"slot":"A","profiles":{"A":{"coins":2},"B":{"coins":1}}}')
    var bad_fraction = JSON.parse_string('{"schema":1.5,"slot":"A","profiles":{"A":{"coins":2},"B":{"coins":1}}}')
    var bad_coin = JSON.parse_string('{"schema":1,"slot":"A","profiles":{"A":{"coins":-2},"B":{"coins":1}}}')
    var bad_type = JSON.parse_string('{"schema":"1","slot":"A","profiles":{"A":{"coins":2},"B":{"coins":1}}}')
    var ok = main.valid(valid_v1) and not main.valid(bad_fraction) and not main.valid(bad_coin) and not main.valid(bad_type)
    print("DEMO_VALIDATION ", "PASS" if ok else "FAIL")
    main.free()
    quit(0 if ok else 1)
