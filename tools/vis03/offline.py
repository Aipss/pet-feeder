"""IDF Python process guard. Deny Internet lookup and connections before any I/O."""
import sys,socket
def guard(event,args):
    if event in {'socket.getaddrinfo','socket.gethostbyname','socket.gethostbyaddr'} or (
        event in {'socket.connect','socket.sendto'} and args[0].family in (socket.AF_INET,socket.AF_INET6)):
        raise OSError('VIS02 offline build')
sys.addaudithook(guard)
