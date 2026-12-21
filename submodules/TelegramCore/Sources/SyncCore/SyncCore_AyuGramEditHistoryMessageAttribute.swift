import Foundation
import Postbox

// MARK: AyuGram
/// One previous version of a message that someone else edited. `text` and `entities` are the content before
/// an edit replaced it; `date` is when that edit was received here.
public struct AyuGramEditHistoryEntry: PostboxCoding, Equatable {
    public let text: String
    public let entities: [MessageTextEntity]
    public let date: Int32
    
    public init(text: String, entities: [MessageTextEntity], date: Int32) {
        self.text = text
        self.entities = entities
        self.date = date
    }
    
    public init(decoder: PostboxDecoder) {
        self.text = decoder.decodeStringForKey("t", orElse: "")
        self.entities = decoder.decodeObjectArrayWithDecoderForKey("e")
        self.date = decoder.decodeInt32ForKey("d", orElse: 0)
    }
    
    public func encode(_ encoder: PostboxEncoder) {
        encoder.encodeString(self.text, forKey: "t")
        encoder.encodeObjectArray(self.entities, forKey: "e")
        encoder.encodeInt32(self.date, forKey: "d")
    }
}

/// Keeps the previous versions of a message that someone else edited (Edit History). Oldest first. Present only
/// while the setting is on and only on incoming (others') messages; it never appears on the account's own messages.
public class AyuGramEditHistoryMessageAttribute: MessageAttribute {
    public let versions: [AyuGramEditHistoryEntry]
    
    public init(versions: [AyuGramEditHistoryEntry]) {
        self.versions = versions
    }
    
    required public init(decoder: PostboxDecoder) {
        self.versions = decoder.decodeObjectArrayWithDecoderForKey("v")
    }
    
    public func encode(_ encoder: PostboxEncoder) {
        encoder.encodeObjectArray(self.versions, forKey: "v")
    }
}

public extension Message {
    var ayuGramEditHistoryAttribute: AyuGramEditHistoryMessageAttribute? {
        for attribute in self.attributes {
            if let attribute = attribute as? AyuGramEditHistoryMessageAttribute {
                return attribute
            }
        }
        return nil
    }
}
