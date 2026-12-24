// The window: the two modes at the top, below them the desks or the settings, and the buttons at the bottom.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid

Item {
    id: pages

    required property Service service
    property bool configuring: false
    readonly property Desk desk: modes.currentIndex === 1 ? receiving : sharing

    // Shows what this laptop does at the moment, without moving there. KEEP this for the moment when the window opens.
    // Later, the user may look at the other mode, and nothing may take them away from there.
    property bool opening: true
    function start() {
        opening = true;
        configuring = false;
        modes.currentIndex = service.page === "receive" ? 1 : 0;
        opening = false;
    }
    Connections {
        target: pages.service
        function onThereChanged() { pages.start(); }
    }

    // The popup in the bar is smaller, and it already has a background and a title
    readonly property bool inBar: Plasmoid.containmentDisplayHints & PlasmaCore.Types.ContainmentDrawsPlasmoidHeading

    Layout.minimumWidth: inBar ? Kirigami.Units.gridUnit * 22 : 680
    Layout.minimumHeight: 360

    // KEEP this. Plasma's own window leaves a part of itself white.
    Rectangle {
        anchors.fill: parent
        visible: !pages.inBar
        color: Kirigami.Theme.backgroundColor
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        PlasmaComponents.TabBar {
            id: modes
            visible: pages.service.there && !pages.configuring
            Layout.fillWidth: true

            PlasmaComponents.TabButton { text: "Share" }
            PlasmaComponents.TabButton { text: "Receive" }
        }

        // Every mode has its own desk. They stand next to each other like the tabs, and the view moves between them.
        Item {
            id: room
            visible: !pages.configuring
            clip: true
            Layout.fillWidth: true
            Layout.fillHeight: true

            // The view is in front of the first desk at 0, and in front of the second one at 1
            property real place: modes.currentIndex
            Behavior on place {
                enabled: !pages.opening
                Glide { time: 300; easing.type: Easing.OutCubic }
            }

            Side { id: sharing; receiving: false }
            Side { id: receiving; receiving: true }

            component Side: Desk {
                // How far it is away from the view, counted in desks
                readonly property real away: Number(receiving) - room.place

                service: pages.service
                x: away * width
                width: room.width
                height: room.height

                // KEEP both. A desk that is only invisible would still get what the user types.
                enabled: Math.abs(away) < 1
                visible: enabled
            }
        }
        Item {
            visible: pages.configuring
            Layout.fillWidth: true
            Layout.fillHeight: true

            Settings {
                desk: pages.desk
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter }
            }
        }
        Buttons {
            desk: pages.desk
            configuring: pages.configuring
            onConfigure: wanted => pages.configuring = wanted
            Layout.fillWidth: true
        }
    }
}
