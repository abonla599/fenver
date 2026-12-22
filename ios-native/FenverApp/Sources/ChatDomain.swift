import Foundation
import Combine

enum MessageRole: String, Equatable {
    case user, assistant
}

struct ChatMessage: Identifiable, Equatable {
    let id: String
    let role: MessageRole
    let text: String
}

struct ChatSession: Identifiable, Equatable {
    let id: String
    let title: String
    let messages: [ChatMessage]
}

struct ChatModel: Identifiable, Equatable {
    let id: String
    let title: String
}

struct HomeRecommendation: Identifiable, Equatable {
    let id: String
    let title: String
    let detail: String
    let prompt: String
    let symbol: String
}

enum OfflineFixture {
    static let sessions = [
        ChatSession(id: "demo-planning", title: "整理今天的任务", messages: [
            ChatMessage(id: "p1", role: .user, text: "帮我整理一下今天的待办 😁"),
            ChatMessage(id: "p2", role: .assistant, text: "这是本地示例回答：先列出待办，再按截止时间和重要性安排。")
        ]),
        ChatSession(id: "demo-reading", title: "读一份资料", messages: [
            ChatMessage(id: "r1", role: .user, text: "如何更高效地阅读资料？"),
            ChatMessage(id: "r2", role: .assistant, text: "这是本地示例回答：先浏览目录、记录疑问，再归纳关键结论。")
        ])
    ]
    static let models = [
        ChatModel(id: "sample-fast", title: "示例 · 快速模型"),
        ChatModel(id: "sample-reasoning", title: "示例 · 推理模型")
    ]
    static let recommendations = [
        HomeRecommendation(id: "plan", title: "整理今天的任务", detail: "列清优先级，找出最值得先做的事。", prompt: "帮我整理今天的任务", symbol: "checklist"),
        HomeRecommendation(id: "read", title: "读一份资料", detail: "梳理结论、要点和疑问。", prompt: "帮我梳理这份资料", symbol: "doc.text"),
        HomeRecommendation(id: "project", title: "继续推进一个项目", detail: "回顾目标，明确下一步行动。", prompt: "帮我推进一个项目", symbol: "arrow.up.right")
    ]
    static let starters = [
        "构思一个出人意料的结尾", "想几个低成本收纳点子", "解释一个反直觉的科学现象"
    ]
}

@MainActor
final class ChatViewModel: ObservableObject {
    @Published private(set) var activeSessionID: String?
    @Published private(set) var selectedModelID = OfflineFixture.models[0].id
    @Published var draft = ""

    let sessions = OfflineFixture.sessions
    let models = OfflineFixture.models

    var currentSession: ChatSession? { sessions.first { $0.id == activeSessionID } }
    var messages: [ChatMessage] { currentSession?.messages ?? [] }
    var title: String { currentSession?.title ?? "新对话" }
    var selectedModelTitle: String { models.first { $0.id == selectedModelID }?.title ?? "选择示例模型" }

    func newChat() {
        activeSessionID = nil
        draft = ""
    }

    func openSession(_ id: String) {
        guard sessions.contains(where: { $0.id == id }) else { return }
        activeSessionID = id
        draft = ""
    }

    func chooseModel(_ id: String) {
        guard models.contains(where: { $0.id == id }) else { return }
        selectedModelID = id
    }

    func fillDraft(_ text: String) {
        draft = text
    }
}
