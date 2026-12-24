// One of the other laptops on the desk: its figure, the light to it, its name and its switch.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents

Item {
    id: laptop

    required property Item desk

    // From the list of laptops
    required property int number
    required property string role
    required property string name
    required property string side
    required property string doing
    required property string text

    // KEEP this. After a click everything moves at once, and does not wait until the service has done it.
    // What the service says counts again when it has caught up, or after a few seconds.
    property string asked: ""
    readonly property string now: asked || doing
    onDoingChanged: if (asked === "off" ? doing === "off" : !["off", "waiting"].includes(doing)) asked = ""
    Timer {
        interval: 6000
        running: laptop.asked !== ""
        onTriggered: laptop.asked = ""
    }

    // Nobody has typed the code on it yet
    readonly property bool isNew: name === ""
    readonly property bool isOn: now === "on"
    readonly property int offset: desk.offsets[number] ?? 0

    // Without a place it belongs on the other desk. And while a code is there, all others make room for it.
    readonly property bool hidden: offset === 0 || (desk.adding && !isNew)

    // How far its hinge is away from the one of this laptop, and where that is in the window
    property real distance: isNew ? Math.sign(offset) * desk.wide : offset * desk.step
    readonly property real spot: desk.home + distance * desk.fit

    // A new laptop appears in its place and does not fly there
    Behavior on distance { enabled: laptop.visible; Glide {} }

    anchors.fill: parent
    opacity: hidden ? 0 : 1
    visible: opacity > 0
    Behavior on opacity { Glide { time: 250 } }

    // The light of a laptop goes behind the ones that are nearer
    z: -Math.abs(offset)

    function turn() {
        asked = now === "off" ? "starting" : "off";
        desk.service.ask("Turn", [String(number), asked === "off" ? "off" : "on"]);
    }

    // The main laptop always gives the warm light
    Light {
        y: laptop.desk.ground
        fit: laptop.desk.fit
        from: laptop.role === "main" ? laptop.desk.home : laptop.spot
        to: laptop.role === "main" ? laptop.spot : laptop.desk.home
        shining: laptop.isOn || (laptop.isNew && laptop.desk.adding)
    }

    Outline {
        x: laptop.spot
        y: laptop.desk.ground
        scale: laptop.desk.fit
        visible: laptop.isNew
        color: laptop.role === "main" ? "#4bcfba" : "#ffa65a"
    }

    // The lid says it: open is on, closed is off, and half open is waiting
    Figure {
        x: laptop.spot
        y: laptop.desk.ground
        scale: laptop.desk.fit
        visible: !laptop.isNew
        openness: laptop.isOn ? 1 : laptop.now === "off" ? 0 : 0.42
        coloured: laptop.isOn
        tip: laptop.role === "main" ? "#7df3d3" : "#ffd76e"
        bend: laptop.role === "main" ? "#4bcfba" : "#ffa65a"
        front: laptop.role === "main" ? "#14a098" : "#ff7043"
    }

    // KEEP this before the switch, so the switch and the menu still get their clicks
    MouseArea {
        x: laptop.spot - 30 * laptop.desk.fit
        y: laptop.desk.ground - 115 * laptop.desk.fit
        width: 150 * laptop.desk.fit
        height: 130 * laptop.desk.fit
        enabled: !laptop.isNew
        cursorShape: Qt.PointingHandCursor
        onClicked: laptop.turn()
    }

    Column {
        x: laptop.spot + 43 * laptop.desk.fit - width / 2
        y: laptop.desk.ground + 20
        width: laptop.desk.step * laptop.desk.fit - 12
        spacing: Kirigami.Units.smallSpacing
        visible: !laptop.isNew

        PlasmaComponents.Label {
            width: parent.width
            text: laptop.name
            textFormat: Text.PlainText
            font.bold: true
            elide: Text.ElideMiddle
            horizontalAlignment: Text.AlignHCenter
        }
        PlasmaComponents.Label {
            id: sentence
            width: parent.width
            text: laptop.asked === "" ? laptop.text : laptop.asked === "off" ? "Off" : "Connecting"
            textFormat: Text.PlainText
            opacity: 0.75
            wrapMode: Text.Wrap
            maximumLineCount: 3
            elide: Text.ElideRight
            horizontalAlignment: Text.AlignHCenter
            color: laptop.now === "problem" ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.textColor

            // A long problem has no room here
            HoverHandler { id: pointer }
            PlasmaComponents.ToolTip {
                text: laptop.text
                visible: pointer.hovered && sentence.truncated
            }
        }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Kirigami.Units.smallSpacing

            PlasmaComponents.Switch {
                anchors.verticalCenter: parent.verticalCenter
                checked: laptop.now !== "off"
                Accessible.name: `${laptop.name} on or off`

                // A click changes the value, so let it follow the laptop again
                onToggled: {
                    laptop.turn();
                    checked = Qt.binding(() => laptop.now !== "off");
                }
            }
            PlasmaComponents.ToolButton {
                icon.name: "overflow-menu-symbolic"
                display: PlasmaComponents.AbstractButton.IconOnly
                text: `More for ${laptop.name}`
                onClicked: menu.popup()

                PlasmaComponents.Menu {
                    id: menu
                    PlasmaComponents.MenuItem {
                        readonly property string other: laptop.side === "left" ? "right" : "left"
                        text: `Put it on the ${other}`
                        icon.name: `go-${other === "left" ? "previous" : "next"}-symbolic`
                        visible: laptop.role === "main"
                        height: visible ? implicitHeight : 0
                        onTriggered: laptop.desk.service.ask("Move", [String(laptop.number), other])
                    }
                    PlasmaComponents.MenuItem {
                        text: "Remove this laptop"
                        icon.name: "edit-delete-symbolic"
                        onTriggered: laptop.desk.service.ask("Remove", [String(laptop.number)])
                    }
                }
            }
        }
    }
}
