// How everything moves to a new place
import QtQuick
import org.kde.kirigami as Kirigami

NumberAnimation {
    property int time: 550

    // KEEP this away from the speed that KDE is set to. Many people have it so fast that a lid would jump and not move.
    // Without animations, KDE makes all of its times 1 or 0.
    duration: Kirigami.Units.longDuration > 1 ? time : 0
    easing.type: Easing.InOutCubic
}
