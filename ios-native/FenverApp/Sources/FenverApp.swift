import SwiftUI

@main
@MainActor
struct FenverApp: App {
    @StateObject private var chat = ChatViewModel()
    var body: some Scene {
        WindowGroup {
            ChatShellView(model: chat)
                .preferredColorScheme(.dark)
        }
    }
}
