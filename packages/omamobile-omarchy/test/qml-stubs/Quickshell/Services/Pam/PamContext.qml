// SPDX-License-Identifier: MIT
import QtQuick

// Stand-in for Quickshell's PamContext: never authenticates.
QtObject {
  property string config: ""
  property string user: ""
  property bool active: false
  property bool responseRequired: false
  property bool messageIsError: false
  signal pamMessage()
  signal completed(int result)
  signal error(int error)
  function start() { active = true; return true }
  function abort() { active = false }
  function respond(text) {}
}
