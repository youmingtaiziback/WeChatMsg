import sys

from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QApplication, QMessageBox, QWidget

from app.ui_pc import mainview
from app.ui_pc.tool.pc_decrypt import pc_decrypt


class ViewController(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('解密')
        self.setWindowIcon(QIcon(':/icons/icons/logo.png'))
        self.view_main_window = None
        self.view_decrypt = None

    def load_pc_decrypt_view(self):
        """Open PC database decrypt view."""
        self.view_decrypt = pc_decrypt.DecryptControl()
        self.view_decrypt.DecryptSignal.connect(self.show_success)
        self.view_decrypt.show()

    def load_main_window(self, username=''):
        """Open PC main window."""
        username = username or ''
        self.view_main_window = mainview.MainWinController(username=username)
        self.view_main_window.setWindowTitle("Chat")
        self.view_main_window.show()
        self.view_main_window.init_ui()

    def show_success(self):
        QMessageBox.about(self, "解密成功", "数据库文件存储在\napp/DataBase/Msg\n文件夹下")


if __name__ == '__main__':
    app = QApplication(sys.argv)
    view = ViewController()
    view.load_main_window()
    sys.exit(app.exec_())
