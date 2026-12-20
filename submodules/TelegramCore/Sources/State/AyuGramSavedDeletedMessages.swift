import Foundation
import Postbox
import SGSimpleSettings

// MARK: AyuGram - Save Deleted Messages
//
// With the setting on, a message that the server reports as deleted is kept in the local database and marked
// with `AyuGramDeletedMessageAttribute` instead of being removed. With the setting off nothing here keeps
// anything, so every deletion runs exactly as it does without this file.
//
// Only deletions that arrive from the server go through here (`updateDeleteMessages`,
// `updateDeleteChannelMessages`, and the places that find out later that a stored message is gone). A message
// the user deletes on this device is removed directly (`deleteMessagesInteractively`) and never reaches this code.

/// Whether `message` was kept by Save Deleted Messages and the setting is still on.
func ayuGramIsKeptDeletedMessage(_ message: Message) -> Bool {
    if !SGSimpleSettings.shared.saveDeletedMessages {
        return false
    }
    return message.ayuGramDeletedAttribute != nil
}

/// Whether a message the server reports as deleted is one to keep.
///
/// Kept: messages written by someone else, in private chats, groups and channels.
/// Not kept:
/// - the account's own messages and everything in Saved Messages: a deletion of those that arrives from the
///   server was made by the user on another device, and it cannot be told apart from one made by the other side;
/// - messages with an auto-delete timer and view-once media: they are meant to disappear;
/// - service messages (joins, pins, calls and the like);
/// - anything outside the Cloud namespace (scheduled messages, quick replies, local messages).
private func ayuGramShouldKeepDeletedMessage(_ message: Message, accountPeerId: PeerId) -> Bool {
    if message.id.namespace != Namespaces.Message.Cloud {
        return false
    }
    let peerId = message.id.peerId
    if peerId.namespace != Namespaces.Peer.CloudUser && peerId.namespace != Namespaces.Peer.CloudGroup && peerId.namespace != Namespaces.Peer.CloudChannel {
        return false
    }
    if peerId == accountPeerId {
        return false
    }
    if !message.flags.contains(.Incoming) {
        return false
    }
    if let author = message.author, author.id == accountPeerId {
        return false
    }
    if message.isSelfExpiring {
        return false
    }
    for media in message.media {
        if media is TelegramMediaAction || media is TelegramMediaExpiredContent {
            return false
        }
    }
    return true
}

/// Marks the messages of `ids` that are to be kept and returns their ids; the caller deletes the rest.
/// A message that already carries the mark is returned as kept. Returns an empty set when the setting is off.
func ayuGramKeepRemotelyDeletedMessages(transaction: Transaction, accountPeerId: PeerId, ids: [MessageId]) -> Set<MessageId> {
    if ids.isEmpty || !SGSimpleSettings.shared.saveDeletedMessages {
        return Set()
    }
    var keptIds = Set<MessageId>()
    let timestamp = Int32(Date().timeIntervalSince1970)
    for id in ids {
        guard let message = transaction.getMessage(id) else {
            continue
        }
        if message.ayuGramDeletedAttribute != nil {
            keptIds.insert(id)
            continue
        }
        if !ayuGramShouldKeepDeletedMessage(message, accountPeerId: accountPeerId) {
            continue
        }
        transaction.updateMessage(id, update: { currentMessage in
            var storeForwardInfo: StoreMessageForwardInfo?
            if let forwardInfo = currentMessage.forwardInfo {
                storeForwardInfo = StoreMessageForwardInfo(authorId: forwardInfo.author?.id, sourceId: forwardInfo.source?.id, sourceMessageId: forwardInfo.sourceMessageId, date: forwardInfo.date, authorSignature: forwardInfo.authorSignature, psaType: forwardInfo.psaType, flags: forwardInfo.flags)
            }
            var attributes = currentMessage.attributes
            attributes.append(AyuGramDeletedMessageAttribute(date: timestamp))
            return .update(StoreMessage(id: currentMessage.id, customStableId: nil, globallyUniqueId: currentMessage.globallyUniqueId, groupingKey: currentMessage.groupingKey, threadId: currentMessage.threadId, timestamp: currentMessage.timestamp, flags: StoreMessageFlags(currentMessage.flags), tags: currentMessage.tags, globalTags: currentMessage.globalTags, localTags: currentMessage.localTags, forwardInfo: storeForwardInfo, authorId: currentMessage.author?.id, text: currentMessage.text, attributes: attributes, media: currentMessage.media))
        })
        keptIds.insert(id)
    }
    return keptIds
}

/// `ids` without the messages Save Deleted Messages keeps (which it marks). `ids` itself when the setting is off.
func ayuGramMessageIdsToDelete(transaction: Transaction, accountPeerId: PeerId, ids: [MessageId]) -> [MessageId] {
    let keptIds = ayuGramKeepRemotelyDeletedMessages(transaction: transaction, accountPeerId: accountPeerId, ids: ids)
    if keptIds.isEmpty {
        return ids
    }
    return ids.filter { !keptIds.contains($0) }
}

/// The global-id form of `ayuGramMessageIdsToDelete`, for `updateDeleteMessages` (private chats and basic groups).
/// A global id that maps to no stored message stays in the result, so the deletion still records it.
func ayuGramGlobalMessageIdsToDelete(transaction: Transaction, accountPeerId: PeerId, globalIds: [Int32]) -> [Int32] {
    if globalIds.isEmpty || !SGSimpleSettings.shared.saveDeletedMessages {
        return globalIds
    }
    var messageIdByGlobalId: [Int32: MessageId] = [:]
    for globalId in globalIds {
        if let id = transaction.messageIdsForGlobalIds([globalId]).first {
            messageIdByGlobalId[globalId] = id
        }
    }
    let keptIds = ayuGramKeepRemotelyDeletedMessages(transaction: transaction, accountPeerId: accountPeerId, ids: Array(messageIdByGlobalId.values))
    if keptIds.isEmpty {
        return globalIds
    }
    return globalIds.filter { globalId in
        if let id = messageIdByGlobalId[globalId] {
            return !keptIds.contains(id)
        }
        return true
    }
}
