import json
import os.path
import time
import traceback

from PyQt5.QtCore import pyqtSignal, QThread, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import QWidget, QMessageBox, QFileDialog

from app.decrypt import get_wx_info, decrypt
from app.log import logger
from app.util import path
from . import decryptUi


class DecryptControl(QWidget, decryptUi.Ui_Dialog):
    DecryptSignal = pyqtSignal(bool)
    get_wxidSignal = pyqtSignal(str)

    def __init__(self, parent=None):
        super(DecryptControl, self).__init__(parent)
        self.setupUi(self)

        self.pushButton_3.clicked.connect(self.decrypt)
        self.btn_getinfo.clicked.connect(self.get_info)
        self.btn_db_dir.clicked.connect(self.select_db_dir)
        self.lineEdit.returnPressed.connect(self.set_wxid)
        self.lineEdit.textChanged.connect(self.set_wxid_)
        self.btn_help.clicked.connect(self.show_help)
        self.info = {}
        self.lineEdit.setFocus()
        self.ready = False
        self.wx_dir = None

    def show_help(self):
        # 定义网页链接
        url = QUrl("https://blog.lc044.love/post/4")
        # 使用QDesktopServices打开网页
        QDesktopServices.openUrl(url)

    # @log
    def get_info(self):
        try:
            result = get_wx_info.get_info()
            print(result)
            if isinstance(result, str):
                QMessageBox.critical(self, "错误", result)
                return
            if not result:
                QMessageBox.critical(self, "错误", "未找到微信账号数据目录")
                return

            self.ready = True
            self.info = result[0]
            self.label_key.setText(self.info.get('key', 'None'))
            self.lineEdit.setText(self.info.get('wxid', 'None'))
            self.label_name.setText(self.info.get('name', 'None'))
            self.label_phone.setText(self.info.get('mobile', 'None'))
            self.label_pid.setText(str(self.info.get('pid', 'None')))
            self.label_version.setText(self.info.get('version', 'Unknown'))
            self.lineEdit.setFocus()
            self.checkBox.setChecked(True)
            self.get_wxidSignal.emit(self.info.get('wxid', 'None'))

            directory = self.info.get('filePath')
            if directory and os.path.exists(directory):
                self.label_db_dir.setText(directory)
                self.wx_dir = directory
                self.checkBox_2.setChecked(True)
                self.label_ready.setText('已就绪')
        except Exception as e:
            print(e)
            QMessageBox.critical(self, "错误", "请确认 macOS 微信已登录，且已授予终端/应用访问微信容器目录的权限")
            logger.error(traceback.format_exc())
            traceback.print_exc()

    def set_wxid_(self):
        self.info['wxid'] = self.lineEdit.text()

    def set_wxid(self):
        self.info['wxid'] = self.lineEdit.text()
        QMessageBox.information(self, "ok", f"wxid修改成功{self.info['wxid']}")

    def select_db_dir(self):
        directory = QFileDialog.getExistingDirectory(
            self, "选取微信文件保存目录——请选择能看到 db_storage 的账号目录",
            path.wx_path()
        )
        db_dir = self._resolve_db_dir(directory)
        if not db_dir:
            QMessageBox.critical(self, "错误", "文件夹选择错误\n请选择能看到 db_storage 的账号目录")
            return

        self.label_db_dir.setText(directory)
        self.wx_dir = directory
        self.checkBox_2.setChecked(True)
        if self.ready:
            self.label_ready.setText('已就绪')

    def _resolve_db_dir(self, directory):
        if not directory:
            return None
        candidates = [
            os.path.join(directory, 'db_storage'),
            directory,
        ]
        for candidate in candidates:
            if not os.path.exists(candidate):
                continue
            if os.path.basename(candidate) == 'db_storage':
                return candidate
            if os.path.exists(os.path.join(candidate, 'message')) or any(name.endswith('.db') for name in os.listdir(candidate)):
                return candidate
        return None

    def _load_key_map(self):
        for filename in (
            os.environ.get('WECHATMSG_KEYS_JSON'),
            os.path.join('app', 'data', 'keys.json'),
            'keys.json',
        ):
            if not filename or not os.path.exists(filename):
                continue
            try:
                with open(filename, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                return {k: v for k, v in data.items() if isinstance(v, str)}
            except Exception:
                logger.warning('读取 keys.json 失败', exc_info=True)
        return {}

    def decrypt(self):
        if not self.ready:
            QMessageBox.critical(self, "错误", "请先获取微信信息")
            return
        if not self.wx_dir:
            QMessageBox.critical(self, "错误", "请先选择微信数据目录")
            return
        if self.lineEdit.text() == 'None':
            QMessageBox.critical(self, "错误", "请填入wxid")
            return
        db_dir = self._resolve_db_dir(self.wx_dir)
        if self.ready and not db_dir:
            QMessageBox.critical(self, "错误", "文件夹选择错误\n请选择能看到 db_storage 的账号目录")
            return
        key_map = self._load_key_map()
        if self.info.get('key') in (None, '', 'None') and not key_map:
            QMessageBox.critical(self, "错误", "未找到数据库密钥\n请设置 WECHATMSG_KEY，或将 per-database keys.json 放到 app/data/keys.json")
            return

        self.thread2 = DecryptThread(db_dir, self.info.get('key'), key_map)
        self.thread2.maxNumSignal.connect(self.setProgressBarMaxNum)
        self.thread2.signal.connect(self.progressBar_view)
        self.thread2.okSignal.connect(self.btnExitClicked)
        self.thread2.start()

    def btnEnterClicked(self):
        # print("enter clicked")
        # 中间可以添加处理逻辑
        # QMessageBox.about(self, "解密成功", "数据库文件存储在app/DataBase/Msg文件夹下")

        self.DecryptSignal.emit(True)
        # self.close()

    def setProgressBarMaxNum(self, max_val):
        self.progressBar.setRange(0, max_val)

    def progressBar_view(self, value):
        """
        进度条显示
        :param value: 进度0-100
        :return: None
        """
        self.progressBar.setProperty('value', value)
        #     self.btnExitClicked()
        #     data.init_database()

    def btnExitClicked(self):
        # print("Exit clicked")
        dic = {
            'wxid': self.info['wxid'],
            'wx_dir': self.wx_dir,
            'name': self.info['name'],
            'mobile': self.info['mobile']
        }
        try:
            if not os.path.exists('./app/data'):
                os.mkdir('./app/data')
            with open('./app/data/info.json', 'w', encoding='utf-8') as f:
                f.write(json.dumps(dic))
        except:
            with open('./info.json', 'w', encoding='utf-8') as f:
                f.write(json.dumps(dic))
        self.DecryptSignal.emit(True)
        self.close()


class DecryptThread(QThread):
    signal = pyqtSignal(str)
    maxNumSignal = pyqtSignal(int)
    okSignal = pyqtSignal(str)

    def __init__(self, db_path, key, key_map=None):
        super(DecryptThread, self).__init__()
        self.db_path = db_path
        self.key = key
        self.key_map = key_map or {}
        self.textBrowser = None

    def __del__(self):
        pass

    def run(self):
        QThread.sleep(1)
        # data.decrypt(self.db_path, self.key)
        output_dir = 'app/DataBase/Msg'
        os.makedirs(output_dir, exist_ok=True)
        tasks = []
        if os.path.exists(self.db_path):
            for root, dirs, files in os.walk(self.db_path):
                for file in files:
                    if file.endswith('.db'):
                        inpath = os.path.join(root, file)
                        relpath = os.path.relpath(inpath, self.db_path).replace(os.sep, '/')
                        db_key = self.key_map.get(relpath) or self.key_map.get(f'db_storage/{relpath}') or self.key
                        if db_key in (None, '', 'None'):
                            continue
                        output_path = os.path.join(output_dir, relpath)
                        os.makedirs(os.path.dirname(output_path), exist_ok=True)
                        tasks.append([db_key, inpath, output_path])
        self.maxNumSignal.emit(len(tasks))
        for i, task in enumerate(tasks):
            decrypt.decrypt(*task)
            self.signal.emit(str(i))
        # print(self.db_path)
        self.okSignal.emit('ok')
        # self.signal.emit('100')


class MyThread(QThread):
    signal = pyqtSignal(str)

    def __init__(self):
        super(MyThread, self).__init__()

    def __del__(self):
        pass

    def run(self):
        for i in range(100):
            self.signal.emit(str(i))
            time.sleep(0.1)
