import SwiftUI

@MainActor
struct ChatShellView: View {
    @ObservedObject var model: ChatViewModel
    @State private var drawerOpen = false
    @State private var modelPickerOpen = false
    @State private var homeEpoch = 0
    @FocusState private var draftFocused: Bool
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        GeometryReader { geometry in
            ZStack(alignment: .leading) {
                FenverTheme.background.ignoresSafeArea()
                VStack(spacing: 0) {
                    topBar
                    Text("离线交互原型 · 仅本地示例，不发送消息")
                        .font(.caption2).foregroundStyle(FenverTheme.muted)
                        .padding(.vertical, 6).accessibilityIdentifier("offline-prototype")
                    if model.messages.isEmpty && model.draft.isEmpty && !draftFocused {
                        HomeDeckView { text in
                            model.fillDraft(text)
                            draftFocused = true
                        }
                        .id(homeEpoch)
                    } else {
                        history
                    }
                    composer
                }
                .accessibilityHidden(drawerOpen)

                if drawerOpen {
                    Color.black.opacity(0.38).ignoresSafeArea()
                        .onTapGesture { setDrawer(false) }
                        .accessibilityHidden(true)
                    drawer
                        .frame(width: min(320, geometry.size.width * 0.86))
                        .frame(maxHeight: .infinity)
                        .background(FenverTheme.surface.ignoresSafeArea())
                        .transition(.move(edge: .leading))
                        .accessibilityAction(.escape) { setDrawer(false) }
                }
            }
        }
        .sheet(isPresented: $modelPickerOpen) { modelPicker }
        .foregroundStyle(FenverTheme.ink)
        .tint(FenverTheme.jade)
    }

    private var topBar: some View {
        HStack(spacing: 8) {
            FenverIconButton(symbol: "line.3.horizontal.decrease", label: "打开会话列表") {
                draftFocused = false
                setDrawer(true)
            }
            VStack(alignment: .leading, spacing: 2) {
                Text("Fenver").font(.caption2).foregroundStyle(FenverTheme.muted)
                Text(model.title).font(.headline).lineLimit(1)
            }
            Spacer(minLength: 6)
            Button {
                draftFocused = false
                modelPickerOpen = true
            } label: {
                HStack(spacing: 5) {
                    Text(model.selectedModelTitle).font(.caption.weight(.semibold)).lineLimit(1)
                    Image(systemName: "chevron.down").font(.caption2)
                }
                .padding(.horizontal, 10)
                .frame(minHeight: 44)
                .background(FenverTheme.surface, in: Capsule())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("选择示例模型")
        }
        .padding(.horizontal, 8)
    }

    private var history: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 16) {
                ForEach(model.messages) { message in
                    HStack {
                        if message.role == .user { Spacer(minLength: 42) }
                        VStack(alignment: .leading, spacing: 5) {
                            Text(message.role == .assistant ? "Fenver · 示例" : "你 · 示例")
                                .font(.caption).foregroundStyle(FenverTheme.muted)
                            Text(message.text).font(.body).textSelection(.enabled)
                                .padding(12)
                                .background(message.role == .assistant ? FenverTheme.surface : FenverTheme.elevated, in: RoundedRectangle(cornerRadius: 18))
                        }
                        if message.role == .assistant { Spacer(minLength: 42) }
                    }
                }
            }
            .padding(16)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    private var composer: some View {
        VStack(alignment: .leading, spacing: 3) {
            HStack(spacing: 4) {
                FenverIconButton(symbol: "plus", label: "附件（未接入）", enabled: false) {}
                TextField("问问 Fenver", text: $model.draft, axis: .vertical)
                    .focused($draftFocused)
                    .lineLimit(1...4)
                    .font(.body)
                    .accessibilityIdentifier("local-draft")
                FenverIconButton(symbol: "mic", label: "语音（未接入）", enabled: false) {}
                FenverIconButton(symbol: "arrow.up", label: "发送（未接入）", enabled: false) {}
            }
            .padding(3)
            .background(FenverTheme.elevated, in: RoundedRectangle(cornerRadius: 24))
            Text("草稿仅保留在当前页面。请勿填写账号或密钥。")
                .font(.caption2).foregroundStyle(FenverTheme.muted).padding(.horizontal, 8)
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 8)
    }

    private var drawer: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Text("Fenver").font(.title2.weight(.semibold))
                Spacer()
                FenverIconButton(symbol: "xmark", label: "关闭侧栏") { setDrawer(false) }
            }
            .padding(.horizontal, 15)

            Button {
                model.newChat()
                homeEpoch += 1
                setDrawer(false)
            } label: {
                Label("新对话", systemImage: "plus").font(.headline)
                    .frame(maxWidth: .infinity, minHeight: 48, alignment: .leading)
                    .padding(.horizontal, 14)
                    .background(FenverTheme.jade, in: RoundedRectangle(cornerRadius: 16))
                    .foregroundStyle(FenverTheme.jadeInk)
            }
            .buttonStyle(.plain).padding(.horizontal, 12)

            ScrollView {
                VStack(alignment: .leading, spacing: 6) {
                    Text("本地示例会话").font(.caption).foregroundStyle(FenverTheme.muted)
                        .padding(.horizontal, 12)
                    ForEach(model.sessions) { session in
                        Button {
                            model.openSession(session.id)
                            homeEpoch += 1
                            setDrawer(false)
                        } label: {
                            Text(session.title)
                                .frame(maxWidth: .infinity, minHeight: 48, alignment: .leading)
                                .padding(.horizontal, 12)
                                .background(model.activeSessionID == session.id ? FenverTheme.elevated : Color.clear, in: RoundedRectangle(cornerRadius: 14))
                        }
                        .buttonStyle(.plain)
                    }
                }
                .padding(.horizontal, 8)
            }

            HStack(spacing: 10) {
                Image(systemName: "person.crop.circle").font(.title2).foregroundStyle(FenverTheme.muted)
                VStack(alignment: .leading, spacing: 3) {
                    Text("离线示例").font(.headline)
                    Text("账号与设置尚未接入").font(.caption).foregroundStyle(FenverTheme.muted)
                }
                Spacer(minLength: 0)
            }
            .padding(18)
        }
        .padding(.top, 8)
    }

    private var modelPicker: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                Text("选择示例模型").font(.title2.weight(.semibold))
                Spacer()
                FenverIconButton(symbol: "xmark", label: "关闭模型选择") { modelPickerOpen = false }
            }
            Text("仅模拟切换界面，不连接任何模型。")
                .font(.subheadline).foregroundStyle(FenverTheme.muted)
            ForEach(model.models) { item in
                Button {
                    model.chooseModel(item.id)
                    modelPickerOpen = false
                } label: {
                    HStack {
                        Text(item.title)
                        Spacer()
                        if model.selectedModelID == item.id {
                            Image(systemName: "checkmark").foregroundStyle(FenverTheme.jade)
                        }
                    }
                    .padding(14)
                    .frame(minHeight: 48)
                    .background(FenverTheme.surface, in: RoundedRectangle(cornerRadius: 14))
                }
                .buttonStyle(.plain)
            }
            Spacer()
        }
        .padding(18)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(FenverTheme.background.ignoresSafeArea())
        .presentationDetents([.medium, .large])
    }

    private func setDrawer(_ open: Bool) {
        if reduceMotion { drawerOpen = open }
        else { withAnimation(.easeOut(duration: 0.20)) { drawerOpen = open } }
    }
}
