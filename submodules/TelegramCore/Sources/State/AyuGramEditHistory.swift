import Foundation
import Postbox
import SGSimpleSettings

// MARK: AyuGram - Edit History
//
// With the setting on, every time someone else edits one of their messages the version before the edit is kept
// on the message (`AyuGramEditHistoryMessageAttribute`). With the setting off nothing here keeps anything, so an
// edit is applied exactly as it is without this file.
//
// The only capture point is `applyEditMessage` in StateReplay+Messages.swift, which every edit update funnels
// through (`updateEditMessage`, `updateEditChannelMessage`). An edit the user makes to their own message is an
// outgoing message, so it is skipped; only incoming messages are kept.

private let ayuGramEditHistoryVersionLimit = 50

/// `message`, the edited copy about to be stored, with the previous version appended to its edit history when the
/// setting is on and the edit is one made by someone else to a text that actually changed. Returns `message`
/// unchanged otherwise.
func ayuGramAppendEditHistory(previous previousMessage: Message, updated message: StoreMessage) -> StoreMessage {
    if !SGSimpleSettings.shared.saveEditHistory {
        return message
    }
    // Only edits made by someone else: the account's own messages are not Incoming.
    if !previousMessage.flags.contains(.Incoming) {
        return message
    }
    let previousText = previousMessage.text
    let previousEntities = previousMessage.textEntitiesAttribute?.entities ?? []
    let newText = message.text
    let newEntities = (message.attributes.first(where: { $0 is TextEntitiesMessageAttribute }) as? TextEntitiesMessageAttribute)?.entities ?? []
    // Record only a genuine change of the text or its formatting. Edits that leave the text alone (media, flags)
    // are not history-worthy and would only add noise.
    if previousText == newText && previousEntities == newEntities {
        return message
    }
    var editDate = Int32(Date().timeIntervalSince1970)
    if let edited = message.attributes.first(where: { $0 is EditedMessageAttribute }) as? EditedMessageAttribute {
        editDate = edited.date
    }
    var versions: [AyuGramEditHistoryEntry] = previousMessage.ayuGramEditHistoryAttribute?.versions ?? []
    versions.append(AyuGramEditHistoryEntry(text: previousText, entities: previousEntities, date: editDate))
    if versions.count > ayuGramEditHistoryVersionLimit {
        versions.removeFirst(versions.count - ayuGramEditHistoryVersionLimit)
    }
    var attributes = message.attributes.filter { !($0 is AyuGramEditHistoryMessageAttribute) }
    attributes.append(AyuGramEditHistoryMessageAttribute(versions: versions))
    return message.withUpdatedAttributes(attributes)
}
