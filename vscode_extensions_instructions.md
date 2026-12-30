# VS Code extensions instructions

## Close Diff Tabs Fix

Diff detection must use each `vscode.Tab`'s `input`: text diffs are
`vscode.TabInputTextDiff` instances. The command now gathers those tabs from
`vscode.window.tabGroups.all` and closes them with `vscode.window.tabGroups.close`.

The previous approach could not work reliably: `activeTextEditor.document` is
a `TextDocument`, not a tab input, and `TextEditor` has no supported `type`
property for detecting diffs. It also checked the active editor repeatedly
without selecting the tab being inspected, so `closeActiveEditor` could not
target the gathered tab.

