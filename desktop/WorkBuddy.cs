using System;
using System.IO;
using System.Text;
using System.Diagnostics;
using System.Threading;
using System.Windows.Automation;

// One Generate action, one identified WorkBuddy window, at most one submission.
// Nothing from the activity materials is used as a window selector or a keyboard command.
internal static class WorkBuddy {
    const int Unknown = 7;
    static readonly Condition Visible =
        new PropertyCondition(AutomationElement.IsOffscreenProperty, false);

    private static AutomationElement Window(string folder) {
        var root = Path.GetFullPath(folder).TrimEnd('\\') + "\\";
        foreach (var name in new []{"WorkBuddy-app", "WorkBuddy"}) {
            foreach (var p in Process.GetProcessesByName(name)) {
                using(p) {
                    try {
                        if (p.MainWindowHandle == IntPtr.Zero ||
                            !p.MainWindowTitle.Contains("WorkBuddy") ||
                            !p.MainModule.FileName.StartsWith(root, StringComparison.OrdinalIgnoreCase)) continue;
                        var window = AutomationElement.FromHandle(p.MainWindowHandle);
                        object pattern;
                        if (window.TryGetCurrentPattern(WindowPattern.Pattern,out pattern)) {
                            var wp=(WindowPattern)pattern;
                            if(wp.Current.WindowVisualState == WindowVisualState.Minimized)
                                wp.SetWindowVisualState(WindowVisualState.Normal);
                        }
                        return window;
                    } catch (System.ComponentModel.Win32Exception) { }
                      catch (InvalidOperationException) { }
                      catch (ElementNotAvailableException) { }
                }
            }
        }
        return null;
    }

    private static AutomationElement Named(AutomationElement root, string name) {
        return root.FindFirst(TreeScope.Descendants,
            new AndCondition(new PropertyCondition(AutomationElement.NameProperty, name), Visible));
    }

    private static bool NewTask(AutomationElement tab) {
        for (int i=0; tab!=null && i<3; i++,tab=TreeWalker.ControlViewWalker.GetParent(tab)) {
            if (tab.Current.Name != "新建任务") return false;
            object pattern;
            if (tab.TryGetCurrentPattern(InvokePattern.Pattern, out pattern)) {
                ((InvokePattern)pattern).Invoke();
                return true;
            }
            if (tab.TryGetCurrentPattern(SelectionItemPattern.Pattern, out pattern)) {
                ((SelectionItemPattern)pattern).Select();
                return true;
            }
        }
        return false;
    }

    private static bool Home(AutomationElement window) {
        // Do not target the composer in an existing chat.
        return Named(window, "新建任务") != null &&
            ((Named(window, "创作文档") != null &&
              (Named(window, "分析数据") != null || Named(window, "代码开发") != null)) ||
             Named(window, "WorkBuddy, 我帮你") != null || Named(window, "WorkBuddy，我帮你") != null);
    }

    private static AutomationElement Composer(AutomationElement window) {
        AutomationElement result = null;
        var editors = window.FindAll(TreeScope.Descendants, new AndCondition(
            new OrCondition(new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Edit),
                            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Document)),
            Visible, new PropertyCondition(AutomationElement.IsKeyboardFocusableProperty, true)));
        foreach (AutomationElement edit in editors) {
            object pattern;
            if (!edit.Current.IsEnabled || edit.Current.IsPassword ||
                !edit.TryGetCurrentPattern(ValuePattern.Pattern, out pattern)) continue;
            var field = (ValuePattern)pattern;
            if (field.Current.IsReadOnly) continue;
            if (result != null || !String.IsNullOrEmpty(field.Current.Value)) return null;
            result = edit;
        }
        return result;
    }

    private static bool Focused(AutomationElement input) {
        var focused = AutomationElement.FocusedElement;
        return focused!=null && input.Current.HasKeyboardFocus && Automation.Compare(input,focused);
    }

    private static bool Receipt(AutomationElement window, string phrase) {
        // Require the job code in the conversation, not just the disappearance of the editor.
        if (Home(window)) return false;
        string prefix = phrase.Substring(0,phrase.IndexOf('。'));
        foreach (AutomationElement label in window.FindAll(TreeScope.Descendants,
            new AndCondition(Visible, new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Text)))) {
            if (label.Current.Name.Contains(prefix)) return true;
        }
        return false;
    }

    private static int Submit(string folder,string phrase) {
        int stage = 1;
        try {
            var clock = Stopwatch.StartNew();
            AutomationElement window=null,tab=null;
            while(clock.ElapsedMilliseconds<20000) {
                try {
                    window=Window(folder);
                    if(window!=null)tab=Named(window,"新建任务");
                    if(tab!=null)break;
                } catch(ElementNotAvailableException) { }
                Thread.Sleep(350);
            }
            if(tab==null)return stage;
            stage=2;
            if (!Home(window) && !NewTask(tab))return stage;
            for(int i=0;i<24 && !Home(window);i++)Thread.Sleep(200);
            if (!Home(window))return stage;
            stage=3;
            AutomationElement editor=null;
            for(int i=0;i<12 && editor==null;i++) {
                editor=Composer(window);
                if(editor==null)Thread.Sleep(180);
            }
            if(editor==null)return stage;
            editor.SetFocus();
            var field=(ValuePattern)editor.GetCurrentPattern(ValuePattern.Pattern);
            if(!Home(window) || !String.IsNullOrEmpty(field.Current.Value))return stage;
            stage=4;
            field.SetValue(phrase);
            for(int i=0;i<10 && field.Current.Value!=phrase;i++)Thread.Sleep(120);
            if(field.Current.Value!=phrase)return stage;
            stage=5;
            Thread.Sleep(250);
            var send=Named(window,"发送") ?? Named(window,"发送消息") ?? Named(window,"发送 (Enter)");
            if(!Home(window) || field.Current.Value!=phrase)return stage;
            object invoke;
            if(send!=null && send.Current.ControlType==ControlType.Button && send.Current.IsEnabled &&
                    send.TryGetCurrentPattern(InvokePattern.Pattern,out invoke)) {
                stage=Unknown;
                ((InvokePattern)invoke).Invoke();
            } else {
                // Some releases expose a nameless send icon. Only submit in the exact
                // verified, focused composer. Never type the prompt into the global input stream.
                if(!Focused(editor) || field.Current.Value!=phrase || !Focused(editor))return stage;
                stage=Unknown;
                System.Windows.Forms.SendKeys.SendWait("{ENTER}");
            }
            for(int i=0;i<24;i++) {
                Thread.Sleep(250);
                if(Receipt(window,phrase))return 0;
            }
        } catch(Exception) {
            // Report the exact phase. Never fall back to a coordinate click or retry a send.
        }
        return stage;
    }

    internal static int Start(string folder) {
        var phrase = new StreamReader(Console.OpenStandardInput(),Encoding.UTF8).ReadToEnd();
        if (!phrase.StartsWith("请为力工推文工作台完成写稿任务 ") || phrase.Length > 1200 ||
            !phrase.Contains("/JygwDrafts/") || !phrase.Contains("/request.md」") ||
            phrase.IndexOf('。')<1) return 4;
        using(var gate=new Mutex(false,@"Local\JygwWorkBuddySubmission")) {
            try { if(!gate.WaitOne(0))return 6; }
            catch(AbandonedMutexException) { }
            try { return Submit(folder,phrase); }
            finally { gate.ReleaseMutex(); }
        }
    }
}
