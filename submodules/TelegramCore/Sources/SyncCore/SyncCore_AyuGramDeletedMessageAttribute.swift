import Foundation
import Postbox

// MARK: AyuGram
/// Marks a message that was deleted on the server by someone else and that Save Deleted Messages kept in the
/// local database. `date` is when the deletion was received here. The message no longer exists on the server.
public class AyuGramDeletedMessageAttribute: MessageAttribute {
    public let date: Int32
    
    public init(date: Int32) {
        self.date = date
    }
    
    required public init(decoder: PostboxDecoder) {
        self.date = decoder.decodeInt32ForKey("d", orElse: 0)
    }
    
    public func encode(_ encoder: PostboxEncoder) {
        encoder.encodeInt32(self.date, forKey: "d")
    }
}

public extension Message {
    var ayuGramDeletedAttribute: AyuGramDeletedMessageAttribute? {
        for attribute in self.attributes {
            if let attribute = attribute as? AyuGramDeletedMessageAttribute {
                return attribute
            }
        }
        return nil
    }
}
