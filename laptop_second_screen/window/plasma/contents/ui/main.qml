// The start of the window. Plasma shows it in two ways: as an icon in the bar with a popup, and as a window.
//
// KEEP this file small, and do not put anything into it that may change. Plasma remembers it until the next sign-in,
// also after an update. Everything else is in a folder with the version as its name, so an update is there at once.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid

PlasmoidItem {
    id: root

    function newest(file) {
        return Qt.resolvedUrl(`../${Plasmoid.metaData.version}/${file}`);
    }

    // The icon is only in the bar while the app runs
    Plasmoid.status: app.item?.runs ? PlasmaCore.Types.ActiveStatus : PlasmaCore.Types.HiddenStatus
    Plasmoid.icon: "io.github.husseinalshargi.LaptopSecondScreen"
    toolTipSubText: app.item?.sentence ?? ""

    // The window has its own settings, so Plasma's button for them has to go
    Component.onCompleted: Plasmoid.removeInternalAction("configure")
    onExpandedChanged: isOpen => {
        if (isOpen) {
            fullRepresentationItem?.item?.start();
        }
    }

    // Below this size, Plasma only shows the icon
    switchWidth: Kirigami.Units.gridUnit * 12
    switchHeight: Kirigami.Units.gridUnit * 12

    Loader {
        id: app
        source: root.newest("App.qml")
    }
    compactRepresentation: Loader {
        Component.onCompleted: setSource(root.newest("Icon.qml"), { app: app.item, plasma: root })
    }
    fullRepresentation: Loader {
        Layout.minimumWidth: item?.Layout.minimumWidth ?? 0
        Layout.minimumHeight: item?.Layout.minimumHeight ?? 0
        Component.onCompleted: setSource(root.newest("Pages.qml"), { service: app.item.service })
    }
}
