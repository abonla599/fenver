import SwiftUI

enum FenverTheme {
    static let background = Color(red: 43.0/255, green: 61.0/255, blue: 52.0/255)
    static let surface = Color(red: 52.0/255, green: 73.0/255, blue: 64.0/255)
    static let elevated = Color(red: 59.0/255, green: 82.0/255, blue: 71.0/255)
    static let outline = Color(red: 77.0/255, green: 104.0/255, blue: 89.0/255)
    static let ink = Color(red: 240.0/255, green: 245.0/255, blue: 242.0/255)
    static let muted = Color(red: 179.0/255, green: 199.0/255, blue: 190.0/255)
    static let jade = Color(red: 92.0/255, green: 199.0/255, blue: 155.0/255)
    static let jadeInk = Color(red: 6.0/255, green: 21.0/255, blue: 15.0/255)
}

struct FenverIconButton: View {
    let symbol: String
    let label: String
    var enabled = true
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Image(systemName: symbol)
                .font(.system(size: 19, weight: .medium))
                .frame(width: 44, height: 44)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .foregroundStyle(enabled ? FenverTheme.ink : FenverTheme.muted.opacity(0.45))
        .disabled(!enabled)
        .accessibilityLabel(Text(label))
    }
}
