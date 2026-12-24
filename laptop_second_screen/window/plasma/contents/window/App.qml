// What the icon in the bar says, and the connection to the app's service.
import QtQuick

Item {
    id: app

    readonly property alias service: service
    readonly property bool runs: service.there

    // The best news of all laptops: "on" before "waiting", and "off" when nothing else is going on
    readonly property string news: {
        service.seen; // KEEP this line. It lets this run again with every change.
        const states = [];
        for (let at = 0; at < service.laptops.count; ++at) {
            states.push(service.laptops.get(at).doing);
        }
        return states.includes("on") ? "on" : states.some(state => state !== "off") ? "waiting" : "off";
    }
    readonly property string sentence: news === "on" ? "The second screen is on"
        : news === "waiting" ? "Waiting for the second screen"
        : service.laptops.count ? "The second screen is off" : "Click to add a second screen"

    Service { id: service }
}
