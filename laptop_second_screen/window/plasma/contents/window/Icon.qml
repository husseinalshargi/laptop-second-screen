// The icon in the bar. A click opens the popup, and another one closes it.
import QtQuick
import org.kde.kirigami as Kirigami

Kirigami.Icon {
    id: icon

    required property App app
    required property Item plasma

    source: Qt.resolvedUrl(`../icons/${app.news}.svg`)
    active: mouse.containsMouse

    MouseArea {
        id: mouse

        // Pressing the button already closes the popup, so remember how it was
        property bool wasOpen: false

        anchors.fill: parent
        hoverEnabled: true
        onPressed: wasOpen = icon.plasma.expanded
        onClicked: icon.plasma.expanded = !wasOpen
    }
}
