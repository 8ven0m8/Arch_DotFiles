import QtQuick

// A button that opens a list above or below itself
Item {
    id: root
    property alias model: list.model
    property string role: "name"
    property int index: 0
    property string icon: ""
    property real unit: 1
    property bool below: false
    property bool opened: false
    property string current: ""
    signal picked(int index)

    implicitWidth: head.implicitWidth
    implicitHeight: head.implicitHeight
    z: opened ? 10 : 0

    FlatButton {
        id: head
        unit: root.unit
        label: (root.icon ? root.icon + "  " : "") + root.current
        onClicked: root.opened = !root.opened
        Keys.onEscapePressed: root.opened = false
    }
    Rectangle {
        visible: root.opened
        color: config.background
        border { width: 2 * root.unit; color: config.frame }
        width: Math.max(240 * root.unit, head.width)
        height: list.contentHeight + 12 * root.unit
        y: root.below ? head.height + 4 * root.unit : -height - 4 * root.unit
    }
    ListView {
        id: list
        visible: root.opened
        width: Math.max(240 * root.unit, head.width) - 12 * root.unit
        height: contentHeight
        x: 6 * root.unit
        y: root.below ? head.height + 10 * root.unit : -height - 10 * root.unit
        interactive: false
        delegate: FlatButton {
            required property int index
            required property var model
            readonly property string title: (model.modelData || model)[root.role] || ""
            // Kept here because the models can only be read from a delegate
            readonly property bool isCurrent: index === root.index
            onIsCurrentChanged: if (isCurrent) root.current = title
            Component.onCompleted: if (isCurrent) root.current = title
            width: ListView.view.width
            unit: root.unit
            label: title
            ink: isCurrent ? config.green : config.text
            onClicked: { root.index = index; root.opened = false; root.picked(index) }
        }
    }
}
