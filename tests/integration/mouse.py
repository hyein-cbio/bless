"""Send SGR mouse reports to a real pager in an 8 x 120 pseudo-terminal."""
from pathlib import Path
import tempfile

from viewer import viewer


def mouse(button, col, row, end='M'):
    # SGR terminal coordinates are one-based, including the pane separator.
    return f'\x1b[<{button};{col};{row}{end}'.encode()


def click(col, row):
    return mouse(0, col, row) + mouse(0, col, row, 'm')


def table(path):
    with viewer('--mouse', path) as send:
        send(b'', b'frozen 0')
        send(mouse(35, 22, 1), b'freeze through column 2', b'\x1b[7mname')
        send(click(22, 1), b'frozen 2', '│'.encode())
        send(click(22, 1), b'frozen 0')
        send(mouse(2, 22, 1) + click(22, 3), b'frozen 0')
        send(click(22, 1), b'frozen 2')
        send(mouse(0, 32, 1) + mouse(32, 48, 1) + mouse(0, 48, 1, 'm'), b'frozen 3')
        send(mouse(0, 48, 1) + mouse(32, 1, 1) + mouse(0, 1, 1, 'm'), b'frozen 0')
        send(mouse(65, 15, 3), b'id01', absent=[b'id00'])
        send(mouse(64, 15, 3), b'id00')
        send(mouse(65, 15, 1), b'col 2/')
        send(mouse(68, 15, 3), b'col 1/')
        send(mouse(67, 15, 3), b'col 2/')
        send(click(19, 1), b'frozen 3')  # second visible slot, third actual column
        send(mouse(69, 15, 3), b'col 5/')
        send(mouse(66, 15, 3), b'col 4/')
        send(click(8, 4) * 2, b'Record', b'ID: id02')
        send(b'i', b'id00', b'frozen 3')
        send(b':freeze ' + click(20, 1) + b'1\r', b'frozen 1')
        send(b'\x1b[200~' + click(20, 1) + b'\x1b[201~j', b'frozen 1', b'id01', absent=[b'id00'])
    for mode in (b'1003', b'1006'):
        assert b'\x1b[?' + mode + b'h' in send.wire
        assert b'\x1b[?' + mode + b'l' in send.wire
    for flags in [(), ('--no-mouse',)]:
        with viewer(*flags, path) as send:
            send(b'', b'frozen 0')
            send(click(22, 1) + b'j', b'frozen 0', b'id01', absent=[b'id00'])
            assert b'\x1b[?1003h' not in send.wire and b'\x1b[?1006h' not in send.wire


def bursts(left, right):
    down = mouse(65, 15, 3)
    up = mouse(64, 15, 3)
    with viewer('--mouse', left) as send:
        send(b'', b'id00')
        send(down * 5, b'\x1b[2;1Hid05', absent=[b'id04'])
        send(up * 3, b'\x1b[2;1Hid02', absent=[b'id01'])
        send(down * 6 + b'j', b'\x1b[2;1Hid09', absent=[b'id08'])
        send(b'G', b'\x1b[2;1Hid24')
        send(down * 6, b'\x1b[2;1Hid29', absent=[b'id28'])
        send(up * 3 + down * 2, b'\x1b[2;1Hid28', absent=[b'id27'])
        send(mouse(65, 15, 1) * 3, b'col 4/')
    with viewer('--mouse', left, right) as send:
        send(b'', b'>sync left')
        frame = send(down * 4, b'\x1b[2;1Hid04', absent=[b'id03'])
        assert frame.count(b'id04') == 2
        send(b's', b'>solo left')
        frame = send(mouse(65, 80, 3) * 3, b'>solo right', b'\x1b[2;62Hid07')
        assert frame.count(b'id04') == 1


def split(left, right):
    with viewer('--mouse', left, right) as send:
        send(b'', b'>sync left')
        send(click(80, 1), b'>sync right', b'frozen 2')
        send(click(5, 3), b'>sync left', b'frozen 0')
        send(b's', b'>solo left')
        frame = send(mouse(65, 80, 3), b'>solo right', b'frozen 2', b'id01')
        assert frame.count(b'id00') == 1
        send(mouse(0, 61, 3) + mouse(32, 75, 3) + mouse(0, 75, 3, 'm'), b'\x1b[1;76H')
        send(click(75, 3) * 2, b'\x1b[1;62H')
        send.resize(6, 80)
        send(b'', b'\x1b[1;42H')
        send(click(45, 1), b'frozen 1')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        files = [Path(tmp) / f'{name}.tsv' for name in ('left', 'right')]
        for path in files:
            path.write_text('ID\tname\tA\tB\tC\tD\tE\tF\tG\n' + ''.join(
                f'id{i:02}\t한글\ta\tb\tc\td\te\tf\tg\n' for i in range(30)))
        table(files[0])
        split(*files)
        bursts(*files)
    print('mouse freeze, drag, wheels, record inspection, split panes and opt-out passed')
