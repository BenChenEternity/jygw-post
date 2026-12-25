using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;

// Only the user pastes and sends. Never inspect the WorkBuddy window or simulate input.
internal static class WorkBuddy {
    internal static bool ValidInstruction(string phrase) {
        if (phrase.Length > 1200 || phrase.IndexOfAny(new[]{'\r','\n','\0'}) >= 0)
            return false;
        var prefix = Regex.Match(phrase, @"^请为力工推文工作台完成(?:写稿|模板)任务 ([0-9A-F]{8})。用文件工具读取「");
        if (!prefix.Success) return false;
        var root = Environment.GetEnvironmentVariable("LOCALAPPDATA");
        if (String.IsNullOrEmpty(root)) root = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        var request = Path.Combine(root, "JygwDrafts", prefix.Groups[1].Value, "request.md");
        return phrase.StartsWith(prefix.Value + request.Replace('\\','/') + "」", StringComparison.OrdinalIgnoreCase)
            && phrase.Contains("reply.json") && File.Exists(request);
    }

    internal static int CopyInstruction() {
        using (var input = new StreamReader(Console.OpenStandardInput(), Encoding.UTF8)) {
            string phrase = input.ReadToEnd();
            if (!ValidInstruction(phrase)) return 2;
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
