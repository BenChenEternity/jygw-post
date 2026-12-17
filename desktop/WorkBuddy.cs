using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;

// Only the user pastes and sends. Never inspect the WorkBuddy window or simulate input.
internal static class WorkBuddy {
    internal static int CopyInstruction() {
        using (var input = new StreamReader(Console.OpenStandardInput(), Encoding.UTF8)) {
            string phrase = input.ReadToEnd();
            if (!phrase.StartsWith("请为力工推文工作台完成写稿任务 ", StringComparison.Ordinal) ||
                phrase.Length > 1200 || !phrase.Contains("/JygwDrafts/") ||
                !phrase.Contains("/request.md」") || phrase.IndexOfAny(new[]{'\r','\n','\0'}) >= 0)
                return 2;
            try {
                var data = new DataObject();
                data.SetText(phrase, TextDataFormat.UnicodeText);
                // Keep the task path out of Windows clipboard history and cloud sync.
                data.SetData("ExcludeClipboardContentFromMonitorProcessing", false, new MemoryStream(new byte[4]));
                // Persist after this short-lived STA helper exits. Retry if the clipboard is busy.
                Clipboard.SetDataObject(data, true, 12, 90);
                return Clipboard.GetText(TextDataFormat.UnicodeText) == phrase ? 0 : 1;
            } catch (ExternalException) {
                return 1;
            }
        }
    }
}
