"""Small NumPy-compatible subset used by ArcadeBlock on PlayStation Vita.

This implements only the operations used by the 1.9.15 cartridges and launcher.
It keeps generated PCM and small vector calculations working without shipping
the full NumPy native stack.
"""
from array import array as _array
import math as _math
import random as _random

_builtins = __import__("builtins")
_builtin_min = _builtins.min
_builtin_max = _builtins.max
_builtin_abs = _builtins.abs
_builtin_any = _builtins.any

class _DType:
    def __init__(self, name, typecode, kind):
        self.name, self.typecode, self.kind = name, typecode, kind
    def __repr__(self): return self.name
    def __eq__(self, other): return self is other or getattr(other, "name", None) == self.name

int16 = _DType("int16", "h", "i")
float32 = _DType("float32", "f", "f")
float64 = _DType("float64", "d", "f")
int64 = _DType("int64", "q", "i")
bool_ = _DType("bool", "b", "b")
pi = _math.pi

def _dtype_for(value=None):
    if isinstance(value, _DType): return value
    if value in (int, "int", "int64"): return int64
    if value in (float, "float", "float64"): return float64
    if value in (bool, "bool"): return bool_
    if isinstance(value, str):
        if value in ("int16", "h"): return int16
        if value in ("float32", "f"): return float32
    return float64

def _cast(value, dtype):
    if dtype is int16:
        value = int(value)
        return _builtin_max(-32768, _builtin_min(32767, value))
    if dtype is int64: return int(value)
    if dtype is bool_: return bool(value)
    if dtype is float32 or dtype is float64: return float(value)
    return value

class ndarray:
    __slots__ = ("_data", "dtype", "shape", "ndim")
    def __init__(self, data, dtype=None, shape=None):
        if isinstance(data, ndarray):
            if dtype is None: dtype = data.dtype
            if shape is None: shape = data.shape
            values = list(data._data)
        else:
            values = list(data)
            if values and isinstance(values[0], (list, tuple, ndarray)):
                rows = [list(row) for row in values]
                width = len(rows[0]) if rows else 0
                values = [v for row in rows for v in row]
                shape = shape or (len(rows), width)
            if shape is None: shape = (len(values),)
        if dtype is None:
            first = next((v for v in values if v is not None), 0.0)
            dtype = int64 if isinstance(first, int) and not isinstance(first, bool) else (bool_ if isinstance(first, bool) else float64)
        self.dtype = _dtype_for(dtype)
        self.shape = tuple(shape)
        self.ndim = len(self.shape)
        self._data = _array(self.dtype.typecode, (_cast(v, self.dtype) for v in values))
        expected = 1
        for n in self.shape: expected *= n
        if expected != len(self._data): raise ValueError("shape does not match data length")
    @property
    def size(self): return len(self._data)
    def __len__(self): return self.shape[0] if self.shape else 0
    def __iter__(self):
        if self.ndim == 1: return iter(self._data)
        width = self.shape[1]
        return (list(self._data[i:i+width]) for i in range(0, len(self._data), width))
    def __bool__(self): return bool(self.size)
    def copy(self): return ndarray(self, self.dtype, self.shape)
    def astype(self, dtype, copy=True): return ndarray(self._data, _dtype_for(dtype), self.shape)
    def reshape(self, *shape):
        if len(shape) == 1 and isinstance(shape[0], (tuple, list)): shape = tuple(shape[0])
        return ndarray(self, self.dtype, shape)
    def tobytes(self, order="C"): return self._data.tobytes()
    def ravel(self): return ndarray(self._data, self.dtype, (self.size,))
    def _value(self, other): return other._data if isinstance(other, ndarray) else other
    def _binary(self, other, fn, dtype=None, reverse=False):
        rhs = self._value(other)
        if isinstance(rhs, (_array, list, tuple)):
            if len(rhs) != self.size: raise ValueError("operands could not be broadcast together")
            values = (fn(b, a) if reverse else fn(a, b) for a, b in zip(self._data, rhs))
        else:
            values = (fn(rhs, a) if reverse else fn(a, rhs) for a in self._data)
        if dtype is None:
            dtype = bool_ if fn in (_op_lt, _op_le, _op_gt, _op_ge, _op_eq, _op_ne) else (self.dtype if self.dtype in (int16, int64) and isinstance(rhs, int) else float64)
        return ndarray(values, dtype, self.shape)
    def __add__(self, o): return self._binary(o, lambda a,b:a+b)
    def __radd__(self, o): return self._binary(o, lambda a,b:a+b, reverse=True)
    def __sub__(self, o): return self._binary(o, lambda a,b:a-b)
    def __rsub__(self, o): return self._binary(o, lambda a,b:a-b, reverse=True)
    def __mul__(self, o): return self._binary(o, lambda a,b:a*b)
    def __rmul__(self, o): return self._binary(o, lambda a,b:a*b, reverse=True)
    def __truediv__(self, o): return self._binary(o, lambda a,b:a/b)
    def __rtruediv__(self, o): return self._binary(o, lambda a,b:a/b, reverse=True)
    def __floordiv__(self, o): return self._binary(o, lambda a,b:a//b)
    def __mod__(self, o): return self._binary(o, lambda a,b:a%b)
    def __rmod__(self, o): return self._binary(o, lambda a,b:a%b, reverse=True)
    def __pow__(self, o): return self._binary(o, lambda a,b:a**b)
    def __neg__(self): return ndarray((-v for v in self._data), self.dtype, self.shape)
    def __abs__(self): return ndarray((_builtin_abs(v) for v in self._data), self.dtype, self.shape)
    def __iadd__(self, o): return self.__add__(o)
    def __isub__(self, o): return self.__sub__(o)
    def __imul__(self, o): return self.__mul__(o)
    def __itruediv__(self, o): return self.__truediv__(o)
    def __and__(self, o): return self._binary(o, lambda a,b:bool(a) and bool(b), bool_)
    def __or__(self, o): return self._binary(o, lambda a,b:bool(a) or bool(b), bool_)
    def __lt__(self,o): return self._binary(o,_op_lt,bool_)
    def __le__(self,o): return self._binary(o,_op_le,bool_)
    def __gt__(self,o): return self._binary(o,_op_gt,bool_)
    def __ge__(self,o): return self._binary(o,_op_ge,bool_)
    def __eq__(self,o): return self._binary(o,_op_eq,bool_)
    def __ne__(self,o): return self._binary(o,_op_ne,bool_)
    def __getitem__(self, index):
        if isinstance(index, tuple):
            if self.ndim != 2 or len(index) != 2: raise IndexError("unsupported index")
            rows, cols = index
            width = self.shape[1]
            row_ids = list(range(self.shape[0]))[rows] if isinstance(rows, slice) else [rows]
            col_ids = list(range(width))[cols] if isinstance(cols, slice) else [cols]
            if isinstance(row_ids, int): row_ids = [row_ids]
            if isinstance(col_ids, int): col_ids = [col_ids]
            vals = [self._data[r*width+c] for r in row_ids for c in col_ids]
            if isinstance(rows, int) and isinstance(cols, int): return vals[0]
            if isinstance(cols, int): return ndarray(vals, self.dtype, (len(row_ids),))
            if isinstance(rows, int): return ndarray(vals, self.dtype, (len(col_ids),))
            return ndarray(vals, self.dtype, (len(row_ids), len(col_ids)))
        if isinstance(index, ndarray):
            if index.dtype is bool_:
                return ndarray((v for v, keep in zip(self._data, index._data) if keep), self.dtype, (sum(bool(x) for x in index._data),))
            return ndarray((self._data[int(i)] for i in index._data), self.dtype, (index.size,))
        if isinstance(index, slice):
            vals = self._data[index]
            if self.ndim == 2:
                width = self.shape[1]
                return ndarray(vals, self.dtype, (len(vals)//width, width))
            return ndarray(vals, self.dtype, (len(vals),))
        return self._data[index]
    def __setitem__(self, index, value):
        if isinstance(index, tuple):
            rows, cols = index
            width = self.shape[1]
            row_ids = list(range(self.shape[0]))[rows] if isinstance(rows, slice) else [rows]
            col_ids = list(range(width))[cols] if isinstance(cols, slice) else [cols]
            if isinstance(row_ids, int): row_ids = [row_ids]
            if isinstance(col_ids, int): col_ids = [col_ids]
            values = value._data if isinstance(value, ndarray) else value
            if isinstance(values, (int, float)): values = [values] * (len(row_ids)*len(col_ids))
            else: values = list(values)
            k = 0
            for r in row_ids:
                for c in col_ids:
                    self._data[r*width+c] = _cast(values[k if len(values)>1 else 0], self.dtype)
                    k += 1
            return
        if isinstance(index, ndarray) and index.dtype is bool_:
            values = value._data if isinstance(value, ndarray) else value
            if isinstance(values, (int,float)): values = [values] * sum(bool(x) for x in index._data)
            else: values = list(values)
            j=0
            for i, keep in enumerate(index._data):
                if keep:
                    self._data[i] = _cast(values[j if len(values)>1 else 0], self.dtype)
                    j+=1
            return
        if isinstance(index, slice):
            values = value._data if isinstance(value, ndarray) else value
            if isinstance(values, (int,float)): values = [values] * len(range(*index.indices(self.size)))
            else: values = list(values)
            self._data[index] = _array(self.dtype.typecode, (_cast(v,self.dtype) for v in values))
            return
        self._data[index] = _cast(value, self.dtype)
    def __repr__(self): return "ndarray(shape=%r, dtype=%r)" % (self.shape, self.dtype)

def _op_lt(a,b): return a < b
def _op_le(a,b): return a <= b
def _op_gt(a,b): return a > b
def _op_ge(a,b): return a >= b
def _op_eq(a,b): return a == b
def _op_ne(a,b): return a != b

def _unary(x, fn, dtype=float64):
    if isinstance(x, ndarray): return ndarray((fn(v) for v in x._data), dtype, x.shape)
    return fn(x)

def sin(x): return _unary(x, _math.sin)
def cos(x): return _unary(x, _math.cos)
def exp(x): return _unary(x, _math.exp)
def floor(x): return _unary(x, _math.floor, int64)
def sign(x): return _unary(x, lambda v: 1 if v > 0 else (-1 if v < 0 else 0), int64)
def abs(x): return _unary(x, _builtin_abs, getattr(x, "dtype", float64))
def sqrt(x): return _unary(x, _math.sqrt)

def linspace(start, stop, num=50, endpoint=True, dtype=None):
    num = _builtin_max(0, int(num))
    if num == 0: return ndarray([], dtype or float64, (0,))
    if num == 1: return ndarray([start], dtype or float64, (1,))
    denominator = num - 1 if endpoint else num
    step = (stop - start) / denominator
    return ndarray((start + i * step for i in range(num)), dtype or float64, (num,))

def arange(start, stop=None, step=1, dtype=None):
    if stop is None: start, stop = 0, start
    vals=[]; x=start
    while (x < stop if step > 0 else x > stop):
        vals.append(x)
        x += step
    return ndarray(vals, dtype, (len(vals),))

def array(values, dtype=None): return ndarray(values, dtype)
def asarray(values, dtype=None):
    if isinstance(values, ndarray):
        return values.astype(dtype) if dtype is not None else values
    return ndarray(values, dtype)
def ascontiguousarray(values, dtype=None): return asarray(values, dtype)
def zeros_like(values, dtype=None): return ndarray([0]*values.size, dtype or values.dtype, values.shape)
def ones_like(values, dtype=None): return ndarray([1]*values.size, dtype or values.dtype, values.shape)
def zeros(shape, dtype=float64):
    if isinstance(shape, int): shape=(shape,)
    total=1
    for n in shape: total*=n
    return ndarray([0]*total, dtype, shape)
def full(shape, value, dtype=None):
    if isinstance(shape,int): shape=(shape,)
    total=1
    for n in shape: total*=n
    return ndarray([value]*total, dtype, shape)
def column_stack(arrays):
    columns=[asarray(a) for a in arrays]
    if not columns: return ndarray([], float64, (0,0))
    n=len(columns[0]); dtype=columns[0].dtype
    values=[]
    for i in range(n):
        for col in columns: values.append(col[i])
    return ndarray(values, dtype, (n,len(columns)))
def concatenate(arrays, axis=0):
    arrays=[asarray(a) for a in arrays]
    if not arrays: return ndarray([], float64, (0,))
    if axis != 0: raise ValueError("only axis=0 is supported")
    if arrays[0].ndim == 2:
        width=arrays[0].shape[1]
        values=[]
        for a in arrays: values.extend(a._data)
        return ndarray(values, arrays[0].dtype, (sum(a.shape[0] for a in arrays),width))
    values=[]
    for a in arrays: values.extend(a._data)
    return ndarray(values, arrays[0].dtype, (len(values),))
def clip(values, low, high):
    if isinstance(values, ndarray):
        return ndarray((_builtin_max(low,_builtin_min(high,v)) for v in values._data), values.dtype, values.shape)
    return _builtin_max(low,_builtin_min(high,values))
def any(values): return _builtin_any(values._data if isinstance(values, ndarray) else values)
def max(values): return _builtin_max(values._data if isinstance(values, ndarray) else values)
def mean(values):
    vals=values._data if isinstance(values,ndarray) else values
    return sum(vals)/len(vals) if len(vals) else 0.0

class signedinteger: pass
def issubdtype(dtype, kind): return getattr(dtype,"kind",None) == "i" if kind is signedinteger else False
class _IInfo:
    min=-32768
    max=32767
def iinfo(dtype): return _IInfo()

class _Random:
    @staticmethod
    def normal(loc=0.0, scale=1.0, size=None):
        if size is None: return _random.gauss(loc, scale)
        if isinstance(size, tuple):
            n=1
            for x in size: n*=x
            shape=size
        else:
            n=int(size)
            shape=(n,)
        return ndarray((_random.gauss(loc,scale) for _ in range(n)),float64,shape)
random = _Random()
