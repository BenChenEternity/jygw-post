using System;
using System.IO;
using System.Drawing;
using System.Windows.Forms;
using System.Threading.Tasks;
using System.Text;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal sealed class Studio : Form {
    private const string Home = "https://studio.jygw.local/index.html";
    private readonly WebView2 view = new WebView2();
    private readonly StreamWriter output = new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false));
    private bool busy, hasDraft;

    [STAThread]
    static void Main(string[] args) {
        if (args.Length==1 && args[0]=="--copy-workbuddy") {
            Environment.ExitCode = WorkBuddy.CopyInstruction();
            return;
        }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Studio());
    }

    private Studio() {
        Text = "力工推文工作台";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        BackColor = Color.White;
        StartPosition = FormStartPosition.CenterScreen;
        AutoScaleMode = AutoScaleMode.Dpi;
        var bounds = Screen.FromPoint(Cursor.Position).WorkingArea;
        float scale;
        using(var g=Graphics.FromHwnd(IntPtr.Zero)) scale=g.DpiX/96f;
        Size = new Size(Math.Min((int)(1610*scale),(int)(bounds.Width*.94)),
                        Math.Min((int)(1020*scale),(int)(bounds.Height*.94)));
        MinimumSize = new Size(Math.Min(920,bounds.Width),Math.Min(610,bounds.Height));
        view.Dock=DockStyle.Fill;
        Controls.Add(view);
        output.AutoFlush = true;
        Shown += LoadWorkspace;
        FormClosing += delegate(object s, FormClosingEventArgs e) {
            if ((busy || hasDraft) && e.CloseReason==CloseReason.UserClosing &&
                MessageBox.Show(busy ? "任务尚未结束。退出会中断任务，如已点击发布，请先在秀米核对是否已保存。" :
                    "退出将清除未发布的本地预览，并停止同步 AI 会话中的修改。确定退出吗？",
                    Text,MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)
                e.Cancel=true;
        };
    }

    private async void LoadWorkspace(object sender,EventArgs e) {
        try {
            string user = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                       "JYGWPost","WebView");
            var env=await CoreWebView2Environment.CreateAsync(null,user);
            await view.EnsureCoreWebView2Async(env);
            var core = view.CoreWebView2;
            core.Settings.AreDevToolsEnabled=false;
            core.Settings.IsStatusBarEnabled=false;
            core.Settings.AreBrowserAcceleratorKeysEnabled=false;
            core.Settings.IsPasswordAutosaveEnabled=false;
            core.Settings.IsGeneralAutofillEnabled=false;
            core.Settings.AreHostObjectsAllowed=false;
            core.SetVirtualHostNameToFolderMapping("studio.jygw.local",
                Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"ui"),CoreWebView2HostResourceAccessKind.Deny);
            core.NewWindowRequested += delegate(object s,CoreWebView2NewWindowRequestedEventArgs a) {
                a.Handled=true;
            };
            core.NavigationStarting += delegate(object s,CoreWebView2NavigationStartingEventArgs a) {
                if(a.Uri!=Home || busy) a.Cancel=true;
            };
            core.WebMessageReceived += delegate(object s,CoreWebView2WebMessageReceivedEventArgs a) {
                if(a.Source!=Home)return;
                var line=a.TryGetWebMessageAsString();
                if(line=="choose-directory" && !busy){
                    // Avoid a nested modal message loop inside the WebView2 callback.
                    BeginInvoke((Action)delegate {
                        using(var picker=new FolderBrowserDialog()){
                            picker.Description="选择包含 department.json 的本地文件夹";
                            picker.ShowNewFolderButton=false;
                            var path=picker.ShowDialog(this)==DialogResult.OK ? picker.SelectedPath : "";
                            core.PostWebMessageAsString("directory:"+path);
                        }
                    });
                    return;
                }
                if(line=="draft" || line=="empty"){hasDraft=line=="draft";return;}
                if(line=="busy"){busy=true;return;}
                if(line=="idle"){busy=false;return;}
                if(line.Length<2 || (line[0]!='!' && line[0]!='+') || line.Contains("\n") || line.Contains("\r"))return;
                output.WriteLine(line);
            };
            core.Navigate(Home);
            await Task.Run((Action)Listen);
        } catch(Exception exc) {
            if(!IsDisposed) {
                MessageBox.Show("无法打开工作台。请检查 Windows 自带的 Microsoft Edge WebView2 运行时。\n"+exc.Message,
                    Text, MessageBoxButtons.OK, MessageBoxIcon.Error);
                Close();
            }
        }
    }

    private void Listen() {
        using(var reader=new StreamReader(Console.OpenStandardInput(),Encoding.UTF8)) {
            while(!IsDisposed) {
                string line=reader.ReadLine();
                if(line==null)break;
                try {
                    Invoke((Action)delegate {
                        if(!IsDisposed && view.CoreWebView2!=null)view.CoreWebView2.PostWebMessageAsString(line);
                    });
                } catch(InvalidOperationException) { return; }
            }
        }
        if(!IsDisposed)BeginInvoke((Action)Close);
    }
}
