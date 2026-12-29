import QtQuick

// Text button: square, highlighted on hover or keyboard focus
Rectangle {
    id: root
    property string label
    property string hint: ""
    property real unit: 1
    property color ink: config.text
    signal clicked()

    implicitWidth: caption.implicitWidth + 20 * unit
    implicitHeight: 34 * unit
    color: mouse.containsMouse || activeFocus ? config.surface : "transparent"
    border.width: activeFocus ? Math.max(1, unit) : 0
    border.color: config.frame
    activeFocusOnTab: true

    Text {
        id: caption
        anchors.centerIn: parent
        text: root.label
        color: mouse.containsMouse ? config.green : root.ink
        font { family: config.font; pixelSize: 16 * root.unit }
    }
    Text {
        visible: root.hint !== "" && (mouse.containsMouse || root.activeFocus)
        anchors { bottom: parent.top; right: parent.right; bottomMargin: 6 * root.unit }
        text: root.hint
        color: config.borders
        font { family: config.font; pixelSize: 14 * root.unit }
    }
    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.clicked()
    }
    Keys.onReturnPressed: clicked()
    Keys.onEnterPressed: clicked()
    Keys.onSpacePressed: clicked()
}
