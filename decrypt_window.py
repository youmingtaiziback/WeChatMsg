import sys

from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QApplication, QMessageBox, QWidget

from app.resources import resource_rc  # noqa: F401
from app.ui_pc.tool.pc_decrypt import pc_decrypt


class ViewController(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('解密')
        self.setWindowIcon(QIcon(':/icons/icons/logo.svg'))
        self.view_decrypt = None

    def load_pc_decrypt_view(self):
        """Open PC database decrypt view."""
        self.view_decrypt = pc_decrypt.DecryptControl(self)
        self.view_decrypt.DecryptSignal.connect(self.show_success)

    def show_success(self):
        QMessageBox.about(self, "解密成功", "数据库文件存储在\napp/DataBase/Msg\n文件夹下")
        self.close()


if __name__ == '__main__':
    app = QApplication(sys.argv)
    view = ViewController()
    view.load_pc_decrypt_view()
    view.show()
    sys.exit(app.exec_())
