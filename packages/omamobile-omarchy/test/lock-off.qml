// SPDX-License-Identifier: MIT
// Patches 0042 (the owner's screen-lock-off marker) and 0041 (idle.displayOff)
// on the patched lock and idle services, run by test/lock-off.
import QtQuick
import QtTest
import Quickshell
import "plugins/lock" as Lock
import "plugins/services/idle" as Idle
import qs.Commons as Commons

TestCase {
  id: tc
  name: "LockOff"

  readonly property string marker: "/etc/omamobile/screen-lock-off"
  readonly property string pam: "/etc/pam.d/omarchy-lock-password"

  Component { id: lockComponent; Lock.Service {} }
  Component { id: idleComponent; Idle.Service {} }
  Component { id: shellComponent; QtObject { property var shellConfig: ({}) } }

  function setFile(path, text) {
    var files = Quickshell.files
    files[path] = text
    Quickshell.files = files
    Quickshell.diskChanged()
  }

  function handler(target) {
    var all = Commons.IpcRegistry.handlers
    for (var i = all.length - 1; i >= 0; i--) {
      if (all[i] && all[i].target === target) return all[i]
    }
    return null
  }

  function startedWith(text) {
    return Quickshell.started.filter(function(a) { return a.join(" ").indexOf(text) >= 0 })
  }

  function makeLock(markerText) {
    Quickshell.started = []
    Quickshell.responder = null
    setFile(pam, "auth required pam_unix.so\n")
    setFile(marker, markerText)
    var svc = createTemporaryObject(lockComponent, tc)
    verify(svc !== null, "the lock service loads")
    verify(handler("lock") !== null, "the lock IPC is registered")
    // The PAM file's FileView loads a moment later, as Quickshell's does.
    tryVerify(function() { return svc.passwordPamConfigured }, 1000, "the lock's PAM file is seen")
    return svc
  }

  // ------------------------------------------------------------ 0042

  function test_without_marker_the_lock_locks() {
    var svc = makeLock("")
    var ipc = handler("lock")
    compare(JSON.parse(ipc.status()).disabled, false, "status: not disabled")
    compare(ipc.lock(), "ok", "lock IPC: ok")
    verify(svc.lockRequested, "the lock is requested")
    compare(svc.lastEvent.indexOf("lock-denied"), -1, "nothing denied")
  }

  function test_with_marker_every_request_is_refused() {
    var svc = makeLock("screen lock off\n")
    var ipc = handler("lock")
    compare(JSON.parse(ipc.status()).disabled, true, "status: disabled")
    compare(ipc.lock(), "disabled", "lock IPC (omarchy-system-lock and all its callers): disabled")
    verify(!svc.lockRequested, "no lock requested")
    verify(!svc.pendingSessionLock, "no session lock pending")
    compare(svc.lastEvent, "lock-denied: disabled", "the log says why")
    compare(svc.beginLock(), false, "an internal request is refused too")
    verify(!svc.lockRequested, "still no lock")
    wait(1200)
    compare(ipc.isLocked(), "false", "nothing locked later either")
  }

  function test_marker_counts_from_the_first_request() {
    // The marker is read at the request, not only by its watcher.
    var svc = makeLock("")
    var files = Quickshell.files
    files[marker] = "on\n"
    Quickshell.files = files
    compare(handler("lock").lock(), "disabled", "a marker made after the start counts without a change event")
    verify(!svc.lockRequested, "no lock")
  }

  function test_removing_the_marker_brings_the_lock_back() {
    var svc = makeLock("on\n")
    var ipc = handler("lock")
    compare(ipc.lock(), "disabled", "off")
    setFile(marker, "")
    compare(JSON.parse(ipc.status()).disabled, false, "status follows the removal")
    compare(ipc.lock(), "ok", "the lock works again")
    verify(svc.lockRequested, "locked")
  }

  function test_an_empty_marker_does_not_count() {
    var svc = makeLock("")
    compare(handler("lock").lock(), "ok", "empty marker: the lock as today")
    verify(svc.lockRequested, "locked")
  }

  function test_stranded_lock_recovery_still_locks() {
    var svc = makeLock("on\n")
    svc.strandedLock = true
    svc.recoverStrandedLock()
    verify(svc.lockRequested, "a stranded lock is taken over, so it can be opened with the PIN")
  }

  // ------------------------------------------------------------ 0041

  function makeIdle(idle) {
    Quickshell.started = []
    Quickshell.responder = null
    var shell = createTemporaryObject(shellComponent, tc)
    shell.shellConfig = { idle: idle }
    var svc = createTemporaryObject(idleComponent, tc, { shell: shell })
    verify(svc !== null, "the idle service loads")
    svc.applyStayAwake(false, false, "test")
    wait(120)   // past 0032's 50 ms re-arm after the timeout settles
    return svc
  }

  function idleMonitorOf(svc) {
    for (var i = 0; i < svc.data.length; i++) {
      var o = svc.data[i]
      if (o && o.respectInhibitors === true && o.timeout !== undefined && o.isIdle !== undefined) return o
    }
    return null
  }

  function test_display_off_alone_arms_the_monitor() {
    var svc = makeIdle({ screensaver: 0, lock: 0, displayOff: 60 })
    var st = JSON.parse(handler("idle").status())
    compare(st.displayOff, 60, "status: displayOff")
    compare(st.lock, 0, "status: lock off")
    compare(svc.firstIdleTimeoutSeconds, 60, "first idle timeout from displayOff")
    var mon = idleMonitorOf(svc)
    verify(mon !== null, "the idle monitor")
    verify(mon.enabled, "the monitor runs with only displayOff set")
    compare(mon.timeout, 60, "monitor timeout")
    mon.isIdle = true
    tryVerify(function() { return startedWith("omarchy-brightness-display off").length === 1 }, 1000, "the display goes off")
    compare(startedWith("omarchy-system-lock").length, 0, "no lock")
    compare(startedWith("omarchy-launch-screensaver").length, 0, "no screensaver")
    verify(svc.lastEvent.indexOf("display-off") >= 0, "logged: " + svc.lastEvent)
  }

  function test_display_off_after_its_delay() {
    var svc = makeIdle({ screensaver: 0, lock: 0, displayOff: 60 })
    // Second step behind a shorter first one: displayOff after its own delay.
    svc.shell.shellConfig = { idle: { screensaver: 1, lock: 0, displayOff: 2 } }
    wait(120)
    compare(svc.displayOffDelaySeconds, 1, "delay after the first idle")
    idleMonitorOf(svc).isIdle = true
    verify(JSON.parse(handler("idle").status()).timers.displayOff, "the display-off timer runs")
    compare(startedWith("omarchy-brightness-display off").length, 0, "not yet")
    tryVerify(function() { return startedWith("omarchy-brightness-display off").length === 1 }, 2500, "off after the delay")
  }

  function test_activity_cancels_the_pending_display_off() {
    var svc = makeIdle({ screensaver: 0, lock: 0, displayOff: 60 })
    svc.shell.shellConfig = { idle: { screensaver: 1, lock: 0, displayOff: 2 } }
    wait(120)
    idleMonitorOf(svc).isIdle = true
    verify(JSON.parse(handler("idle").status()).timers.displayOff, "the display-off timer runs")
    // What activity does once the cycle may be cancelled (with a screensaver
    // up, upstream keeps the cycle armed; that path is unchanged).
    svc.cancelIdleCycle("activity")
    verify(!JSON.parse(handler("idle").status()).timers.displayOff, "timer stopped")
    wait(1500)
    compare(startedWith("omarchy-brightness-display off").length, 0, "no display off after activity")
  }

  function test_without_display_off_nothing_changes() {
    var svc = makeIdle({ screensaver: 0, lock: 60 })
    var st = JSON.parse(handler("idle").status())
    compare(st.displayOff, 0, "displayOff off by default")
    compare(svc.firstIdleTimeoutSeconds, 60, "the lock alone, as today")
    idleMonitorOf(svc).isIdle = true
    tryVerify(function() { return startedWith("omarchy-system-lock").length === 1 }, 1000, "the idle lock, as today")
    compare(startedWith("omarchy-brightness-display off").length, 0, "no display-off step")
  }

  function test_all_off_disables_the_monitor() {
    var svc = makeIdle({ screensaver: 0, lock: 0 })
    verify(!svc.idleTimersEnabled, "no timers")
    verify(!idleMonitorOf(svc).enabled, "monitor off")
  }
}
