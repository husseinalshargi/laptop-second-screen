// The settings of the whole app. The ones of a single laptop are in its own menu.
import QtQuick
import QtQuick.Layouts
import org.kde.kcmutils as KCMUtils
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents

Kirigami.FormLayout {
    id: settings

    required property Item desk
    readonly property Service service: desk.service

    // Some settings only make sense for the laptop that shares, and when there is another one
    readonly property bool sharing: !desk.receiving && desk.mine.length > 0

    // KEEP the way that the controls follow the service, so they never show something that is not true.
    // A click changes their value, so each of them goes back to following it.
    PlasmaComponents.Switch {
        Kirigami.FormData.label: "When I sign in:"
        text: "Start the second screen"
        checked: settings.service.autostart
        onToggled: {
            settings.service.ask("Autostart", [checked ? "on" : "off"]);
            checked = Qt.binding(() => settings.service.autostart);
        }
    }

    // KDE has its own page for all keys
    PlasmaComponents.Button {
        Kirigami.FormData.label: "Turn all on or off:"
        text: settings.service.keys || "No keys"
        icon.name: "configure-shortcuts"
        onClicked: KCMUtils.KCMLauncher.openSystemSettings("kcm_keys")
    }

    // KDE has its own question for this, and shows it when the switch goes on
    PlasmaComponents.Switch {
        Kirigami.FormData.label: "Second laptop:"
        text: "Can click and type here"
        visible: settings.sharing
        checked: settings.service.control
        onToggled: {
            settings.service.ask("Control", [checked ? "on" : "off"]);
            checked = Qt.binding(() => settings.service.control);
        }
    }

    ColumnLayout {
        Kirigami.FormData.label: "Picture:"
        Kirigami.FormData.labelAlignment: Qt.AlignTop
        visible: settings.sharing
        spacing: 0

        // People can also write another number into the file. Then none of these is chosen.
        Repeater {
            model: [[50, "Best"], [25, "Normal"], [10, "For a slow network"]]
            delegate: PlasmaComponents.RadioButton {
                required property var modelData
                readonly property bool chosen: settings.service.quality === modelData[0]

                text: `${modelData[1]}, up to ${modelData[0]} Mbit/s`
                checked: chosen
                onClicked: {
                    settings.service.ask("Quality", [String(modelData[0])]);
                    checked = Qt.binding(() => chosen);
                }
            }
        }
    }

    Kirigami.UrlButton {
        Kirigami.FormData.label: `Version ${settings.service.version}:`
        text: "What is new"
        url: "https://github.com/husseinalshargi/laptop-second-screen/releases"
    }
}
