extends RefCounted
## QA-only adapter for root viewport Controls. Keep the instance alive while enabled.

var _snapshot: Callable
var _controls: Dictionary = {}
var _snapshot_callback: JavaScriptObject
var _targets_callback: JavaScriptObject
var _installed := false

static func enabled() -> bool:
    return OS.has_feature("web") and OS.has_feature("release_guard_qa")

func install(snapshot: Callable, controls: Dictionary) -> bool:
    if not enabled() or _installed:
        return false
    if not snapshot.is_valid():
        return false
    if JavaScriptBridge.eval("['__releaseGuard','__releaseGuardSnapshotJson','__releaseGuardTargetsJson'].some(k=>Object.hasOwn(window,k))", true):
        return false
    for target in controls:
        if not target is String or target.is_empty() or target.length() > 100:
            return false
        if not controls[target] is Control:
            return false
    _snapshot = snapshot
    _controls = controls.duplicate()
    _snapshot_callback = JavaScriptBridge.create_callback(_snapshot_json)
    _targets_callback = JavaScriptBridge.create_callback(_targets_json)
    var window = JavaScriptBridge.get_interface("window")
    window.__releaseGuardSnapshotJson = _snapshot_callback
    window.__releaseGuardTargetsJson = _targets_callback
    JavaScriptBridge.eval("""
    (() => {
    function parseResult(callback) {
      const result = {};
      callback(result);
      if (typeof result.json !== "string") throw Error("Release Guard callback did not supply JSON");
      return JSON.parse(result.json);
    }
    window.__releaseGuard = {
      snapshot: () => parseResult(window.__releaseGuardSnapshotJson),
      targets: () => {
        const c = document.querySelectorAll('canvas');
        if (c.length !== 1) return {};
        const r = c[0].getBoundingClientRect();
        return Object.fromEntries(Object.entries(parseResult(window.__releaseGuardTargetsJson))
          .map(([name, p]) => [name, [r.left+p[0]*r.width, r.top+p[1]*r.height]]));
      }
    };
    })();
    """, true)
    _installed = true
    return true

func uninstall() -> void:
    if not _installed:
        return
    JavaScriptBridge.eval("delete window.__releaseGuard; delete window.__releaseGuardSnapshotJson; delete window.__releaseGuardTargetsJson", true)
    _installed = false
    _snapshot_callback = null
    _targets_callback = null
    _controls.clear()
    _snapshot = Callable()

func _snapshot_json(args: Array) -> void:
    if args.size() != 1 or not args[0] is JavaScriptObject:
        return
    if not _snapshot.is_valid():
        push_error("Release Guard snapshot callback is no longer valid")
        return
    var data = _snapshot.call()
    if not data is Dictionary:
        push_error("Release Guard snapshot must be a Dictionary")
        return
    args[0].json = JSON.stringify(data)

func _targets_json(args: Array) -> void:
    if args.size() != 1 or not args[0] is JavaScriptObject:
        return
    var points = {}
    for key in _controls:
        var control = _controls[key]
        if not is_instance_valid(control) or not control.is_inside_tree() or not control.is_visible_in_tree():
            continue
        if control.get_viewport() != control.get_tree().root or control.size.x <= 0 or control.size.y <= 0:
            continue
        var rect: Rect2 = control.get_viewport().get_visible_rect()
        if rect.size.x <= 0 or rect.size.y <= 0:
            continue
        var center: Vector2 = control.get_global_transform_with_canvas() * (control.size * 0.5)
        if not rect.has_point(center):
            continue
        # Root viewport's final transform includes window stretch and letterbox offsets.
        var window_size := Vector2(control.get_window().size)
        if window_size.x <= 0 or window_size.y <= 0:
            continue
        var output_center: Vector2 = control.get_viewport().get_final_transform() * center
        var uv: Vector2 = output_center / window_size
        if uv.x >= 0 and uv.x < 1 and uv.y >= 0 and uv.y < 1:
            points[key] = [uv.x, uv.y]
    args[0].json = JSON.stringify(points)
