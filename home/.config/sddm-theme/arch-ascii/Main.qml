import QtQuick
import "frames.js" as Logo

Rectangle {
    id: root
    width: 1440
    height: 900
    color: config.background

    // Everything is sized for a 900px tall screen and scaled from there
    readonly property real unit: height / 900
    property bool busy: false
    property string message: ""
    property bool failed: false

    function login() {
        if (busy)
            return
        busy = true
        failed = false
        message = "Checking…"
        sddm.login(user.text, password.text, session.index)
    }
    function closeLists() {
        session.opened = false
        layout.opened = false
        users.opened = false
    }

    Connections {
        target: sddm
        function onLoginFailed() {
            root.busy = false
            root.failed = true
            root.message = "Wrong password, try again"
            password.text = ""
            password.forceActiveFocus()
        }
        function onLoginSucceeded() { root.message = "Welcome" }
        function onInformationMessage(message) { root.busy = false; root.message = message }
    }

    // Never leave the password box locked if no answer comes back
    Timer {
        interval: 20000
        running: root.busy
        onTriggered: { root.busy = false; root.message = "No answer, try again"; password.forceActiveFocus() }
    }

    MouseArea {
        anchors.fill: parent
        onClicked: { root.closeLists(); password.forceActiveFocus() }
    }

    // --- animated logo, same frames as the lock screen
    Text {
        id: logo
        property int frame: 0
        anchors { horizontalCenter: parent.horizontalCenter; verticalCenter: parent.verticalCenter
                  verticalCenterOffset: -16 * root.unit }
        textFormat: Text.StyledText
        text: frames[frame]
        // The frames hold the golden colours; theme.conf.user may name ten others
        readonly property var golden: ["#5E5445", "#6E5F4A", "#80674B", "#956F4D", "#AC7A50",
                                       "#C48654", "#D08B57", "#D9A578", "#DDBF9E", "#DDD5C4"]
        readonly property var frames: {
            const shades = String(config.logo || "").split(" ")
            if (shades.length !== 10 || !shades.every(c => /^#[0-9A-F]{6}$/.test(c)))
                return Logo.frames
            return Logo.frames.map(f => f.replace(/#[0-9A-F]{6}/g, c => {
                const i = golden.indexOf(c)
                return i < 0 ? c : shades[i]
            }))
        }
        color: config.borders
        font { family: config.font; pixelSize: 12.1 * root.unit
               features: { "calt": 0, "liga": 0 } }
        Timer {
            interval: 125
            repeat: true
            running: true
            onTriggered: logo.frame = (logo.frame + 1) % logo.frames.length
        }
    }

    // --- clock
    Column {
        anchors { top: parent.top; right: parent.right; margins: 30 * root.unit }
        Text {
            id: time
            anchors.right: parent.right
            color: config.accent
            font { family: config.font; pixelSize: 84 * root.unit; bold: true }
        }
        Text {
            id: date
            anchors.right: parent.right
            color: config.borders
            font { family: config.font; pixelSize: 20 * root.unit }
        }
        Timer {
            interval: 1000
            repeat: true
            running: true
            triggeredOnStart: true
            onTriggered: {
                const now = new Date()
                time.text = Qt.formatTime(now, "HH:mm")
                date.text = Qt.formatDate(now, "dddd, dd MMMM yyyy")
            }
        }
    }

    // --- login box
    Column {
        id: box
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom
                  bottomMargin: (osk.shown ? osk.height + 16 : 40) * (osk.shown ? 1 : root.unit) }
        spacing: 8 * root.unit
        width: 340 * root.unit
        z: 5

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.message !== "" ? root.message
                : keyboard && keyboard.capsLock ? "Caps Lock is on" : ""
            color: root.failed ? config.urgent : config.accent
            font { family: config.font; pixelSize: 16 * root.unit }
            height: 20 * root.unit
        }

        Rectangle {
            width: parent.width
            height: 50 * root.unit
            color: config.surface
            border { width: 2 * root.unit
                     color: root.failed ? config.urgent : root.busy ? config.green : config.frame }

            Text {
                id: lock
                anchors { left: parent.left; leftMargin: 14 * root.unit; verticalCenter: parent.verticalCenter }
                text: "\u{f033e}"
                color: config.borders
                font { family: config.font; pixelSize: 18 * root.unit }
            }
            TextInput {
                id: password
                anchors { left: lock.right; right: eye.left; margins: 10 * root.unit
                          verticalCenter: parent.verticalCenter }
                focus: true
                clip: true
                enabled: !root.busy
                echoMode: eye.shown ? TextInput.Normal : TextInput.Password
                passwordCharacter: "\u25a0"
                inputMethodHints: Qt.ImhHiddenText | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                                  | Qt.ImhNoAutoUppercase
                color: config.text
                selectionColor: config.frame
                font { family: config.font; pixelSize: 18 * root.unit
                       letterSpacing: eye.shown ? 0 : 3 * root.unit }
                onTextEdited: { root.failed = false; root.message = "" }
                onAccepted: root.login()
                KeyNavigation.tab: eye
                Text {
                    visible: password.text === ""
                    text: "Password"
                    color: config.borders
                    font { family: config.font; pixelSize: 18 * root.unit }
                }
            }
            FlatButton {
                id: eye
                property bool shown: false
                unit: root.unit
                anchors { right: go.left; verticalCenter: parent.verticalCenter }
                label: shown ? "\u{f0209}" : "\u{f0208}"
                ink: config.borders
                onClicked: { shown = !shown; password.forceActiveFocus() }
                KeyNavigation.tab: go
            }
            FlatButton {
                id: go
                unit: root.unit
                anchors { right: parent.right; rightMargin: 8 * root.unit; verticalCenter: parent.verticalCenter }
                label: "\u{f0054}"
                ink: config.frame
                onClicked: root.login()
            }
        }
    }

    // --- user and session, bottom left
    Row {
        anchors { left: parent.left; bottom: parent.bottom; margins: 24 * root.unit }
        spacing: 8 * root.unit
        z: 6
        Picker {
            id: users
            unit: root.unit
            icon: "\u{f0004}"
            model: userModel
            index: Math.max(userModel.lastIndex, 0)
            onOpenedChanged: if (opened) session.opened = false
            onPicked: password.forceActiveFocus()
        }
        Picker {
            id: session
            unit: root.unit
            icon: "\u{f0379}"
            model: sessionModel
            index: Math.max(sessionModel.lastIndex, 0)
            onOpenedChanged: if (opened) users.opened = false
            onPicked: password.forceActiveFocus()
        }
    }
    QtObject {
        id: user
        readonly property string text: users.current
    }

    // --- power, bottom right
    Row {
        anchors { right: parent.right; bottom: parent.bottom; margins: 24 * root.unit }
        spacing: 4 * root.unit
        z: 4
        FlatButton {
            unit: root.unit; label: "\u{f030c}"; hint: "On-screen keyboard"
            visible: osk.status === Loader.Ready
            onClicked: { osk.shown = !osk.shown; password.forceActiveFocus() }
        }
        FlatButton {
            unit: root.unit; label: "\u{f04b2}"; hint: "Suspend"
            visible: sddm.canSuspend; onClicked: sddm.suspend()
        }
        FlatButton {
            unit: root.unit; label: "\u{f0709}"; hint: "Restart"
            visible: sddm.canReboot; onClicked: sddm.reboot()
        }
        FlatButton {
            unit: root.unit; label: "\u{f0425}"; hint: "Shut down"; ink: config.urgent
            visible: sddm.canPowerOff; onClicked: sddm.powerOff()
        }
    }

    // --- keyboard layout, top left
    Picker {
        id: layout
        visible: current !== ""
        anchors { left: parent.left; top: parent.top; margins: 24 * root.unit }
        unit: root.unit
        icon: "\u{f030c}"
        below: true
        role: "longName"
        model: keyboard ? keyboard.layouts : []
        index: keyboard ? keyboard.currentLayout : 0
        onPicked: index => { keyboard.currentLayout = index; password.forceActiveFocus() }
    }

    Loader {
        id: osk
        property bool shown: false
        source: "Keyboard.qml"
        width: Math.min(parent.width, 1100 * root.unit)
        anchors.horizontalCenter: parent.horizontalCenter
        y: shown ? parent.height - height : parent.height
        visible: shown
        z: 20
    }

    Component.onCompleted: password.forceActiveFocus()
}
