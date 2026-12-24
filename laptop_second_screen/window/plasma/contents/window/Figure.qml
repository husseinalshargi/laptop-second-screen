// A laptop from the side, drawn like in the app's icon. Its position is the hinge between the lid and the keyboard.
import QtQuick
import org.kde.kirigami as Kirigami

Item {
    id: figure

    // How far the lid is open, from 0 to 1
    property real openness: 0
    // Without colour, the laptop is grey
    property bool coloured: false
    property color tip: "#7df3d3"
    property color bend: "#4bcfba"
    property color front: "#14a098"

    // Making it smaller must not move the hinge
    transformOrigin: Item.TopLeft

    readonly property int arm: 112
    readonly property int thickness: 17
    readonly property color grey: Qt.tint(Kirigami.Theme.backgroundColor, Qt.alpha(Kirigami.Theme.textColor, 0.35))

    // KEEP this kind of animation. The lid often gets a new goal while it still moves, and this one does not jerk then.
    Glide { id: pace }
    Behavior on openness { SmoothedAnimation { velocity: -1; duration: pace.duration } }

    // The keyboard
    Arm {
        x: -figure.thickness / 2
        y: -figure.thickness / 2
        width: figure.arm + figure.thickness
        height: figure.thickness
        from: figure.bend
        to: figure.front
        direction: Gradient.Horizontal
    }

    // The lid. It turns around the hinge, and closed it lies on the keyboard with a small gap between them.
    Arm {
        x: -figure.thickness / 2
        y: -figure.arm - figure.thickness / 2 - (figure.thickness + 2) * Math.max(0, 1 - 4 * figure.openness)
        width: figure.thickness
        height: figure.arm + figure.thickness
        from: figure.tip
        to: figure.bend
        direction: Gradient.Vertical
        transform: Rotation {
            origin.x: figure.thickness / 2
            origin.y: figure.arm + figure.thickness / 2
            angle: 90 - 103 * figure.openness
        }
    }

    component Arm: Rectangle {
        id: arm
        property color from
        property color to
        property int direction

        radius: figure.thickness / 2
        color: figure.grey
        antialiasing: true

        Rectangle {
            anchors.fill: parent
            radius: parent.radius
            antialiasing: true
            opacity: figure.coloured ? 1 : 0
            gradient: Gradient {
                orientation: arm.direction
                GradientStop { position: 0; color: arm.from }
                GradientStop { position: 1; color: arm.to }
            }
            Behavior on opacity { Glide {} }
        }
    }
}
