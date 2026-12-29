import gc
import inspect
import unittest
import weakref

import wrapt


@wrapt.lru_cache
def cached_function(x):
    return x * 2


@wrapt.lru_cache(maxsize=32)
def cached_function_with_args(x):
    return x * 2


class CachedClass:
    @wrapt.lru_cache
    def method(self, x):
        return x * 2

    @wrapt.lru_cache(maxsize=32)
    @classmethod
    def class_method(cls, x):
        return x * 3

    @wrapt.lru_cache
    @staticmethod
    def static_method(x):
        return x * 4


class TestPlainFunction(unittest.TestCase):
    def setUp(self):
        cached_function.cache_clear()

    def test_returns_correct_result(self):
        self.assertEqual(cached_function(5), 10)

    def test_caching(self):
        cached_function(5)
        cached_function(5)
        info = cached_function.cache_info()
        self.assertEqual(info.hits, 1)
        self.assertEqual(info.misses, 1)

    def test_cache_clear(self):
        cached_function(5)
        cached_function.cache_clear()
        info = cached_function.cache_info()
        self.assertEqual(info.hits, 0)
        self.assertEqual(info.misses, 0)
        self.assertEqual(info.currsize, 0)

    def test_different_args_cached_separately(self):
        cached_function(1)
        cached_function(2)
        cached_function(1)
        info = cached_function.cache_info()
        self.assertEqual(info.hits, 1)
        self.assertEqual(info.misses, 2)
        self.assertEqual(info.currsize, 2)

    def test_cache_info_before_call(self):
        @wrapt.lru_cache
        def uncalled(x):
            return x

        self.assertIsNone(uncalled.cache_info())


class TestPlainFunctionWithArgs(unittest.TestCase):
    def setUp(self):
        cached_function_with_args.cache_clear()

    def test_returns_correct_result(self):
        self.assertEqual(cached_function_with_args(5), 10)

    def test_maxsize_passed_through(self):
        cached_function_with_args(5)
        info = cached_function_with_args.cache_info()
        self.assertEqual(info.maxsize, 32)

    def test_cache_parameters(self):
        cached_function_with_args(5)
        params = cached_function_with_args.cache_parameters()
        self.assertEqual(params["maxsize"], 32)
        self.assertFalse(params["typed"])


class CachedClassWithState:
    def __init__(self, factor):
        self.factor = factor

    @wrapt.lru_cache
    def method(self, x):
        return x * self.factor


class TestInstanceMethod(unittest.TestCase):
    def test_returns_correct_result(self):
        obj = CachedClass()
        self.assertEqual(obj.method(5), 10)

    def test_caching(self):
        obj = CachedClass()
        obj.method(5)
        obj.method(5)
        info = obj.method.cache_info()
        self.assertEqual(info.hits, 1)
        self.assertEqual(info.misses, 1)

    def test_per_instance_separate_caches(self):
        obj1 = CachedClass()
        obj2 = CachedClass()
        obj1.method(5)
        obj2.method(5)
        info1 = obj1.method.cache_info()
        info2 = obj2.method.cache_info()
        self.assertEqual(info1.misses, 1)
        self.assertEqual(info2.misses, 1)

    def test_per_instance_correct_self(self):
        obj1 = CachedClassWithState(2)
        obj2 = CachedClassWithState(3)
        self.assertEqual(obj1.method(5), 10)
        self.assertEqual(obj2.method(5), 15)

    def test_instance_not_retained_by_cache(self):
        obj = CachedClass()
        ref = weakref.ref(obj)
        obj.method(5)
        del obj
        gc.collect()
        self.assertIsNone(ref())

    def test_cache_clear_per_instance(self):
        obj = CachedClass()
        obj.method(5)
        obj.method.cache_clear()
        obj.method(5)
        info = obj.method.cache_info()
        self.assertEqual(info.hits, 0)
        self.assertEqual(info.misses, 1)

    def test_cache_info_before_call(self):
        obj = CachedClass()
        self.assertIsNone(obj.method.cache_info())

    def test_non_hashable_instance(self):
        class Unhashable:
            __hash__ = None

            @wrapt.lru_cache
            def method(self, x):
                return x * 2

        obj = Unhashable()
        self.assertEqual(obj.method(5), 10)
        self.assertEqual(obj.method(5), 10)


class TestInstanceMethodCacheParameters(unittest.TestCase):
    def test_cache_parameters(self):
        obj = CachedClassSmall()
        obj.method(5)
        params = obj.method.cache_parameters()
        self.assertEqual(params["maxsize"], 2)
        self.assertFalse(params["typed"])

    def test_cache_parameters_before_call(self):
        obj = CachedClass()
        self.assertIsNone(obj.method.cache_parameters())


class CachedClassSmall:
    @wrapt.lru_cache(maxsize=2)
    def method(self, x):
        return x * 2


class TestInstanceMethodEviction(unittest.TestCase):
    def test_per_instance_maxsize(self):
        obj = CachedClassSmall()
        obj.method(1)
        obj.method(2)
        info = obj.method.cache_info()
        self.assertEqual(info.currsize, 2)
        self.assertEqual(info.maxsize, 2)

    def test_eviction_within_instance(self):
        obj = CachedClassSmall()
        obj.method(1)
        obj.method(2)
        obj.method(3)  # evicts 1
        obj.method(1)  # miss, was evicted
        info = obj.method.cache_info()
        self.assertEqual(info.misses, 4)
        self.assertEqual(info.currsize, 2)

    def test_eviction_independent_across_instances(self):
        obj1 = CachedClassSmall()
        obj2 = CachedClassSmall()
        obj1.method(1)
        obj1.method(2)
        obj1.method(3)  # evicts 1 from obj1
        obj2.method(1)
        obj2.method(2)
        info2 = obj2.method.cache_info()
        self.assertEqual(info2.misses, 2)
        self.assertEqual(info2.currsize, 2)
        obj1.method(1)
        info1 = obj1.method.cache_info()
        self.assertEqual(info1.misses, 4)


class TestClassMethod(unittest.TestCase):
    def setUp(self):
        CachedClass.class_method.cache_clear()

    def test_returns_correct_result(self):
        self.assertEqual(CachedClass.class_method(5), 15)

    def test_caching(self):
        CachedClass.class_method(5)
        CachedClass.class_method(5)
        info = CachedClass.class_method.cache_info()
        self.assertEqual(info.hits, 1)
        self.assertEqual(info.misses, 1)

    def test_access_via_instance(self):
        CachedClass.class_method(5)
        obj = CachedClass()
        obj.class_method(5)
        info = obj.class_method.cache_info()
        self.assertEqual(info.hits, 1)
        self.assertEqual(info.misses, 1)

    def test_maxsize_passed_through(self):
        CachedClass.class_method(5)
        info = CachedClass.class_method.cache_info()
        self.assertEqual(info.maxsize, 32)


class TestInheritedClassMethod(unittest.TestCase):
    def test_preserves_bound_class_with_separate_caches(self):
        # A class method inherited by a subclass must receive the class
        # through which it was called, not the class of the first call.
        # Each class has its own cache, stored on that class, in the same
        # way each instance has its own cache for an instance method.

        for child_first in (False, True):
            with self.subTest(child_first=child_first):
                calls = []

                class Base:
                    @wrapt.lru_cache(maxsize=32)
                    @classmethod
                    def method(cls, value):
                        calls.append((cls, value))
                        return cls, value

                class Child(Base):
                    pass

                first, second = (Child, Base) if child_first else (Base, Child)
                self.assertEqual(first.method(1), (first, 1))
                self.assertEqual(second.method(1), (second, 1))
                self.assertEqual(second.method(2), (second, 2))
                self.assertEqual(first().method(1), (first, 1))
                self.assertEqual(second().method(1), (second, 1))
                self.assertEqual(calls, [(first, 1), (second, 1), (second, 2)])

                first_info = first.method.cache_info()
                second_info = second.method.cache_info()
                self.assertEqual(
                    (first_info.hits, first_info.misses, first_info.currsize),
                    (1, 1, 1),
                )
                self.assertEqual(
                    (second_info.hits, second_info.misses, second_info.currsize),
                    (1, 2, 2),
                )
                self.assertEqual(first_info.maxsize, 32)
                self.assertEqual(second_info.maxsize, 32)

                second.method.cache_clear()
                self.assertEqual(second.method.cache_info().currsize, 0)
                self.assertEqual(first.method.cache_info().currsize, 1)

    def test_cache_stored_on_bound_class(self):
        # The cache lives in the __dict__ of the class the method was
        # bound to, not the class defining the method, and a subclass
        # does not inherit the cache of its base class.

        class Base:
            @wrapt.lru_cache
            @classmethod
            def method(cls, value):
                return cls, value

        class Child(Base):
            pass

        def cache_attrs(cls):
            return [key for key in vars(cls) if key.startswith("_lru_cache_method_")]

        self.assertIsNone(Child.method.cache_info())
        self.assertEqual(cache_attrs(Base), [])
        self.assertEqual(cache_attrs(Child), [])

        Child.method(1)

        self.assertEqual(len(cache_attrs(Child)), 1)
        self.assertEqual(cache_attrs(Base), [])
        self.assertIsNone(Base.method.cache_info())

        Base.method(1)

        self.assertEqual(len(cache_attrs(Base)), 1)
        self.assertEqual(cache_attrs(Base), cache_attrs(Child))

    def test_subclass_not_retained_by_cache(self):
        # Because the cache is stored on the subclass itself rather than
        # in a shared cache keyed by class, a dynamically created
        # subclass is garbage collected normally after use.

        class Base:
            @wrapt.lru_cache
            @classmethod
            def method(cls, value):
                return value

        Child = type("Child", (Base,), {})
        Child.method(1)
        ref = weakref.ref(Child)
        del Child
        gc.collect()

        self.assertIsNone(ref())

    def test_preserves_bound_class_with_stacked_decorator(self):
        # A decorator applied between lru_cache and classmethod must
        # still be called on every cache miss, with the correct class,
        # while the class method itself receives the class through which
        # it was called. Guards against the cache bypassing __wrapped__
        # by reaching through to the underlying function.

        audited = []
        calls = []

        @wrapt.decorator
        def audit(wrapped, instance, args, kwargs):
            audited.append((instance, args))
            return wrapped(*args, **kwargs)

        class Base:
            @wrapt.lru_cache
            @audit
            @classmethod
            def method(cls, value):
                calls.append((cls, value))
                return cls, value

        class Child(Base):
            pass

        self.assertEqual(Base.method(1), (Base, 1))
        self.assertEqual(Child.method(1), (Child, 1))
        self.assertEqual(Child.method(2), (Child, 2))
        self.assertEqual(Child.method(1), (Child, 1))

        self.assertEqual(calls, [(Base, 1), (Child, 1), (Child, 2)])
        self.assertEqual(audited, [(Base, (1,)), (Child, (1,)), (Child, (2,))])

        base_info = Base.method.cache_info()
        child_info = Child.method.cache_info()
        self.assertEqual(
            (base_info.hits, base_info.misses, base_info.currsize), (0, 1, 1)
        )
        self.assertEqual(
            (child_info.hits, child_info.misses, child_info.currsize), (1, 2, 2)
        )


class TestStaticMethod(unittest.TestCase):
    def setUp(self):
        CachedClass.static_method.cache_clear()

    def test_returns_correct_result(self):
        self.assertEqual(CachedClass.static_method(5), 20)

    def test_caching(self):
        CachedClass.static_method(5)
        CachedClass.static_method(5)
        info = CachedClass.static_method.cache_info()
        self.assertEqual(info.hits, 1)
        self.assertEqual(info.misses, 1)

    def test_access_via_instance(self):
        CachedClass.static_method(5)
        obj = CachedClass()
        obj.static_method(5)
        info = obj.static_method.cache_info()
        self.assertEqual(info.hits, 1)
        self.assertEqual(info.misses, 1)


class OverrideBase:
    def __init__(self):
        self.base_calls = 0
        self.derived_calls = 0

    @wrapt.lru_cache
    def compute(self, x):
        self.base_calls += 1
        return x * 2


class OverrideDerived(OverrideBase):
    @wrapt.lru_cache
    def compute(self, x):
        self.derived_calls += 1
        return super().compute(x) + 1


class TestOverriddenMethodWithSuper(unittest.TestCase):
    def test_super_call_returns_correct_result(self):
        obj = OverrideDerived()
        self.assertEqual(obj.compute(10), 21)

    def test_super_call_does_not_recurse(self):
        # Regression test: a subclass method decorated with lru_cache that
        # called the base method via super() used to recurse forever because
        # the base and derived methods shared a single per-instance cache
        # slot derived from the method name alone.
        obj = OverrideDerived()
        try:
            result = obj.compute(10)
        except RecursionError:
            self.fail("super() call recursed instead of reaching base method")
        self.assertEqual(result, 21)

    def test_both_bodies_execute_once(self):
        obj = OverrideDerived()
        obj.compute(10)
        self.assertEqual(obj.derived_calls, 1)
        self.assertEqual(obj.base_calls, 1)

    def test_base_and_derived_cached_independently(self):
        obj = OverrideDerived()
        obj.compute(10)
        obj.compute(10)
        # Second call is served from both caches, so neither body re-runs.
        self.assertEqual(obj.derived_calls, 1)
        self.assertEqual(obj.base_calls, 1)
        info = obj.compute.cache_info()
        self.assertEqual(info.hits, 1)
        self.assertEqual(info.misses, 1)

    def test_base_class_instance_unaffected(self):
        obj = OverrideBase()
        self.assertEqual(obj.compute(10), 20)
        self.assertEqual(obj.base_calls, 1)
        self.assertEqual(obj.derived_calls, 0)

    def test_separate_instances_have_separate_caches(self):
        obj1 = OverrideDerived()
        obj2 = OverrideDerived()
        obj1.compute(10)
        obj2.compute(10)
        self.assertEqual(obj1.derived_calls, 1)
        self.assertEqual(obj2.derived_calls, 1)
        self.assertEqual(obj1.base_calls, 1)
        self.assertEqual(obj2.base_calls, 1)


class ProxyWrapped:
    def __init__(self, a):
        self.a = a


class ProxyCached(wrapt.BaseObjectProxy):
    @wrapt.lru_cache
    def compute(self, x):
        return self.a + x


class ProxyCachedWithState(wrapt.BaseObjectProxy):
    def __init__(self, wrapped, factor):
        super().__init__(wrapped)
        self._self_factor = factor

    @wrapt.lru_cache
    def compute(self, x):
        return self._self_factor * x


class SlottedWrapped:
    __slots__ = ("a",)

    def __init__(self, a):
        self.a = a


class TestObjectProxySubclass(unittest.TestCase):
    def test_returns_correct_result(self):
        obj = ProxyCached(ProxyWrapped(1))
        self.assertEqual(obj.compute(10), 11)

    def test_caching(self):
        obj = ProxyCached(ProxyWrapped(1))
        obj.compute(10)
        obj.compute(10)
        info = obj.compute.cache_info()
        self.assertEqual(info.hits, 1)
        self.assertEqual(info.misses, 1)

    def test_cache_not_stored_on_wrapped_object(self):
        wrapped = ProxyWrapped(1)
        obj = ProxyCached(wrapped)
        obj.compute(10)
        cache_attrs = [k for k in vars(wrapped) if k.startswith("_lru_cache_")]
        self.assertEqual(cache_attrs, [])

    def test_per_proxy_state_not_shared_for_same_wrapped_object(self):
        # Two proxies over the same wrapped object must keep independent
        # per-instance caches keyed to their own proxy state, not a single
        # cache stored on the shared wrapped object.
        wrapped = ProxyWrapped(1)
        obj1 = ProxyCachedWithState(wrapped, 2)
        obj2 = ProxyCachedWithState(wrapped, 10)
        self.assertEqual(obj1.compute(5), 10)
        self.assertEqual(obj2.compute(5), 50)

    def test_proxy_garbage_collected_with_long_lived_wrapped(self):
        # The cache must be stored on the proxy, not the wrapped object, so
        # a proxy is not kept alive by a wrapped object that outlives it.
        registry = []

        def make_and_use():
            backing = ProxyWrapped(7)
            registry.append(backing)
            proxy = ProxyCached(backing)
            proxy.compute(4)
            return weakref.ref(proxy)

        ref = make_and_use()
        gc.collect()
        self.assertIsNone(ref())

    def test_wrapped_object_without_dict(self):
        # A wrapped object that does not accept arbitrary attributes (for
        # example one using __slots__) must not cause the cache storage to
        # fail, since the cache is stored on the proxy.
        obj = ProxyCached(SlottedWrapped(1))
        self.assertEqual(obj.compute(10), 11)
        self.assertEqual(obj.compute(10), 11)
        info = obj.compute.cache_info()
        self.assertEqual(info.hits, 1)
        self.assertEqual(info.misses, 1)


class TestInvalidArguments(unittest.TestCase):
    # Invalid keyword arguments must be rejected when the decorator is
    # created, as functools.lru_cache does, rather than on the first
    # call of the decorated function.

    def test_unknown_keyword_argument(self):
        with self.assertRaises(TypeError):
            wrapt.lru_cache(unknown=1)

    def test_non_integer_maxsize(self):
        with self.assertRaises(TypeError):
            wrapt.lru_cache(maxsize="x")

    def test_float_maxsize(self):
        with self.assertRaises(TypeError):
            wrapt.lru_cache(maxsize=1.5)


class TestIntrospection(unittest.TestCase):
    def test_function_name(self):
        self.assertEqual(cached_function.__name__, "cached_function")

    def test_function_qualname(self):
        self.assertEqual(cached_function.__qualname__, "cached_function")

    def test_function_signature(self):
        sig = inspect.signature(cached_function)
        self.assertEqual(list(sig.parameters), ["x"])

    def test_method_name(self):
        self.assertEqual(CachedClass.method.__name__, "method")

    def test_method_qualname(self):
        self.assertEqual(CachedClass.method.__qualname__, "CachedClass.method")

    def test_bound_method_signature(self):
        obj = CachedClass()
        sig = inspect.signature(obj.method)
        self.assertEqual(list(sig.parameters), ["x"])


if __name__ == "__main__":
    unittest.main()
