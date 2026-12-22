import SwiftUI

private struct DeckTopKey: PreferenceKey {
    static var defaultValue: CGFloat = 0
    static func reduce(value: inout CGFloat, nextValue: () -> CGFloat) { value = nextValue() }
}

struct HomeDeckView: View {
    let onSuggestion: (String) -> Void
    @State private var expanded = false
    @State private var listAtTop = true
    @GestureState private var gestureY: CGFloat = 0
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @ScaledMetric(relativeTo: .body) private var expandedCardHeight: CGFloat = 142
    @ScaledMetric(relativeTo: .body) private var compactHeight: CGFloat = 80

    var body: some View {
        GeometryReader { proxy in
            if expanded {
                ScrollView {
                    VStack(spacing: 12) {
                        GeometryReader { geometry in
                            Color.clear.preference(key: DeckTopKey.self, value: geometry.frame(in: .named("deck-scroll")).minY)
                        }
                        .frame(height: 0)
                        heading
                        ForEach(OfflineFixture.recommendations) { item in expandedCard(item) }
                    }
                    .padding(.vertical, 18)
                    .padding(.horizontal, 18)
                    .frame(maxWidth: 460)
                    .frame(maxWidth: .infinity)
                }
                .coordinateSpace(name: "deck-scroll")
                .onPreferenceChange(DeckTopKey.self) { listAtTop = $0 >= -1 }
                .simultaneousGesture(deckGesture)
            } else {
                VStack(spacing: 10) {
                    Spacer(minLength: 8)
                    heading
                    compactStack
                    Spacer(minLength: 8)
                    if proxy.size.height >= 300 {
                        VStack(spacing: 0) {
                            ForEach(OfflineFixture.starters, id: \.self) { title in
                                Button { onSuggestion(title) } label: {
                                    HStack(spacing: 10) {
                                        Image(systemName: "sparkle").foregroundStyle(FenverTheme.muted)
                                        Text(title).multilineTextAlignment(.leading)
                                        Spacer(minLength: 0)
                                    }
                                    .frame(minHeight: 44)
                                }
                                .buttonStyle(.plain)
                                .foregroundStyle(FenverTheme.ink)
                            }
                        }
                        .padding(.horizontal, 10)
                    }
                }
                .padding(.horizontal, 18)
                .frame(maxWidth: 460)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .contentShape(Rectangle())
                .simultaneousGesture(deckGesture)
            }
        }
        .accessibilityAction(named: Text(expanded ? "收起推荐" : "展开推荐")) { setExpanded(!expanded) }
    }

    private var heading: some View {
        VStack(spacing: 5) {
            Text("你好，欢迎回来").font(.subheadline).foregroundStyle(FenverTheme.muted)
            Text("今天，想推进哪件事？")
                .font(.title2.weight(.semibold))
                .foregroundStyle(FenverTheme.ink)
                .multilineTextAlignment(.center)
        }
        .accessibilityElement(children: .combine)
    }

    private var compactStack: some View {
        let item = OfflineFixture.recommendations[0]
        return Button { setExpanded(true) } label: {
            ZStack(alignment: .top) {
                RoundedRectangle(cornerRadius: 18).fill(FenverTheme.elevated).padding(.horizontal, 22).offset(y: 12)
                RoundedRectangle(cornerRadius: 18).fill(FenverTheme.elevated).padding(.horizontal, 10).offset(y: 6)
                HStack(spacing: 12) {
                    Image(systemName: item.symbol).foregroundStyle(FenverTheme.jade)
                    VStack(alignment: .leading, spacing: 4) {
                        Text(item.title).font(.headline)
                        Text(item.detail).font(.subheadline).foregroundStyle(FenverTheme.muted)
                    }
                    Spacer(minLength: 4)
                    Image(systemName: "chevron.down").foregroundStyle(FenverTheme.muted)
                }
                .padding(14)
                .frame(minHeight: compactHeight)
                .background(FenverTheme.surface, in: RoundedRectangle(cornerRadius: 18))
            }
            .frame(height: compactHeight)
            .padding(.bottom, 12)
            .offset(y: reduceMotion ? 0 : min(0, max(-20, gestureY * 0.18)))
        }
        .buttonStyle(.plain)
        .foregroundStyle(FenverTheme.ink)
        .accessibilityLabel("展开推荐")
    }

    private func expandedCard(_ item: HomeRecommendation) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Label(item.title, systemImage: item.symbol).font(.headline)
            Text(item.detail).font(.subheadline).foregroundStyle(FenverTheme.muted)
            Spacer(minLength: 4)
            Button { onSuggestion(item.prompt) } label: {
                Text("填入输入框").font(.subheadline.weight(.medium))
                    .frame(maxWidth: .infinity, minHeight: 44)
                    .background(FenverTheme.elevated, in: RoundedRectangle(cornerRadius: 12))
            }
            .buttonStyle(.plain)
        }
        .foregroundStyle(FenverTheme.ink)
        .padding(16)
        .frame(maxWidth: .infinity, minHeight: expandedCardHeight, alignment: .leading)
        .background(FenverTheme.surface, in: RoundedRectangle(cornerRadius: 20))
    }

    private var deckGesture: some Gesture {
        DragGesture(minimumDistance: 12)
            .updating($gestureY) { value, state, _ in state = value.translation.height }
            .onEnded { value in
                let dy = value.translation.height
                guard abs(dy) > abs(value.translation.width) else { return }
                if !expanded && dy < -20 { setExpanded(true) }
                else if expanded && listAtTop && dy > 20 { setExpanded(false) }
            }
    }

    private func setExpanded(_ value: Bool) {
        if reduceMotion { expanded = value }
        else { withAnimation(.easeOut(duration: 0.22)) { expanded = value } }
        if !value { listAtTop = true }
    }
}
