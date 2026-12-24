// The row at the bottom. It always has the button for the next step on its right.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents

RowLayout {
    id: buttons

    required property Item desk
    required property bool configuring
    signal configure(bool wanted)

    // Without the app's service, no button of the desk can do anything
    readonly property bool ready: desk.service.there && !configuring

    Layout.margins: Kirigami.Units.largeSpacing
    spacing: Kirigami.Units.smallSpacing

    PlasmaComponents.ToolButton {
        id: gear
        text: "Settings"
        display: PlasmaComponents.AbstractButton.IconOnly
        visible: buttons.desk.service.there
        checked: buttons.configuring
        onClicked: buttons.configure(!buttons.configuring)

        // KDE's icons have no gear
        contentItem: Kirigami.Icon {
            implicitWidth: Kirigami.Units.iconSizes.smallMedium
            implicitHeight: implicitWidth
            source: Qt.resolvedUrl("../icons/gear.svg")
            isMask: true
            color: Kirigami.Theme.textColor
        }
        PlasmaComponents.ToolTip { text: gear.text }
    }
    PlasmaComponents.Label {
        Layout.fillWidth: true
        elide: Text.ElideRight
        opacity: 0.75
        text: buttons.desk.settled && !buttons.configuring && buttons.desk.service.keys !== ""
            ? `${buttons.desk.service.keys} turns it on or off` : ""
    }

    PlasmaComponents.Button {
        text: "Done"
        visible: buttons.configuring
        onClicked: buttons.configure(false)
    }
    PlasmaComponents.Button {
        text: buttons.desk.typed ? "Type the code again" : "Cancel"
        visible: buttons.ready && (buttons.desk.adding || buttons.desk.typed)
        onClicked: buttons.desk.service.ask("Cancel")
    }
    PlasmaComponents.Button {
        text: "Connect"
        visible: buttons.ready && buttons.desk.typing
        onClicked: buttons.desk.connect()
    }
    PlasmaComponents.Button {
        text: "Add a laptop"
        icon.name: "list-add-symbolic"
        visible: buttons.ready && !buttons.desk.receiving && !buttons.desk.adding
        onClicked: buttons.desk.service.ask("Add")
    }
}
