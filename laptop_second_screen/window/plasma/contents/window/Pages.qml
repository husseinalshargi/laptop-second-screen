// The window: the two modes at the top, below them the desk or the settings, and the buttons at the bottom.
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

    // Shows what this laptop does at the moment. KEEP this for the moment when the window opens.
    // Later, the user may look at the other mode, and nothing may take them away from there.
    function start() {
        configuring = false;
        modes.currentIndex = service.page === "receive" ? 1 : 0;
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
        Desk {
            id: table
            service: pages.service
            receiving: modes.currentIndex === 1
            visible: !pages.configuring
            Layout.fillWidth: true
            Layout.fillHeight: true
        }
        Item {
            visible: pages.configuring
            Layout.fillWidth: true
            Layout.fillHeight: true

            Settings {
                desk: table
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter }
            }
        }
        Buttons {
            desk: table
            configuring: pages.configuring
            onConfigure: wanted => pages.configuring = wanted
            Layout.fillWidth: true
        }
    }
}
