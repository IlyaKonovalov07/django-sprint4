from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import CommentForm, PostForm, ProfileForm
from .models import Category, Comment, Post

POSTS_PER_PAGE = 10
DELETED_CATEGORY_SLUG = '~'


def _published():
    return Q(
        is_published=True,
        category__is_published=True,
        pub_date__lte=timezone.now(),
    )


def _related_posts():
    return Post.objects.select_related('author', 'category', 'location')


def _visible_post(request, post_id):
    visible = _published()
    if request.user.is_authenticated:
        visible |= Q(author=request.user)
    return get_object_or_404(_related_posts().filter(visible), pk=post_id)


def _set_deleted_category(post):
    # Старый пост остаётся у автора после удаления его категории.
    if post.category_id is None:
        post.category = Category(
            title='Без категории', slug=DELETED_CATEGORY_SLUG,
        )


def _paginate_posts(request, posts):
    posts = posts.annotate(comment_count=Count('comments')).order_by(
        '-pub_date', '-pk',
    )
    return Paginator(posts, POSTS_PER_PAGE).get_page(request.GET.get('page'))


def index(request):
    page_obj = _paginate_posts(request, _related_posts().filter(_published()))
    return render(request, 'blog/index.html', {'page_obj': page_obj})


def category_posts(request, category_slug):
    category = get_object_or_404(
        Category, slug=category_slug, is_published=True,
    )
    posts = _related_posts().filter(_published(), category=category)
    return render(request, 'blog/category.html', {
        'category': category,
        'page_obj': _paginate_posts(request, posts),
    })


def profile(request, username):
    profile_user = get_object_or_404(get_user_model(), username=username)
    posts = _related_posts().filter(author=profile_user)
    is_owner = request.user == profile_user
    if not is_owner:
        posts = posts.filter(_published())
    page_obj = _paginate_posts(request, posts)
    if is_owner:
        for post in page_obj:
            _set_deleted_category(post)
    return render(request, 'blog/profile.html', {
        'profile': profile_user,
        'page_obj': page_obj,
    })


@login_required
def edit_profile(request):
    form = ProfileForm(instance=request.user)
    if request.method == 'POST':
        form = ProfileForm(request.POST, instance=request.user)
        if form.is_valid():
            profile_user = form.save()
            return redirect('blog:profile', username=profile_user.username)
    return render(request, 'blog/user.html', {'form': form})


def _render_post_detail(request, post, form):
    _set_deleted_category(post)
    return render(request, 'blog/detail.html', {
        'post': post,
        'form': form,
        'comments': post.comments.select_related('author'),
    })


def post_detail(request, post_id):
    return _render_post_detail(
        request, _visible_post(request, post_id), CommentForm(),
    )


@login_required
def create_post(request):
    form = PostForm()
    if request.method == 'POST':
        form = PostForm(request.POST, request.FILES)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = request.user
            post.save()
            return redirect('blog:profile', username=request.user.username)
    return render(request, 'blog/create.html', {'form': form})


@login_required
def edit_post(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    if post.author_id != request.user.pk:
        return redirect('blog:post_detail', post_id=post_id)
    form = PostForm(instance=post)
    if request.method == 'POST':
        form = PostForm(request.POST, request.FILES, instance=post)
        if form.is_valid():
            form.save()
            return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/create.html', {'form': form})


@login_required
def delete_post(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    if post.author_id != request.user.pk:
        return redirect('blog:post_detail', post_id=post_id)
    if request.method == 'POST':
        post.delete()
        return redirect('blog:profile', username=request.user.username)
    return render(request, 'blog/create.html', {
        'form': PostForm(instance=post),
    })


@login_required
@require_POST
def add_comment(request, post_id):
    post = _visible_post(request, post_id)
    form = CommentForm(request.POST)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.post = post
        comment.author = request.user
        comment.save()
        return redirect('blog:post_detail', post_id=post_id)
    return _render_post_detail(request, post, form)


@login_required
def edit_comment(request, post_id, comment_id):
    post = _visible_post(request, post_id)
    comment = get_object_or_404(Comment, pk=comment_id, post=post)
    if comment.author_id != request.user.pk:
        return redirect('blog:post_detail', post_id=post_id)
    form = CommentForm(instance=comment)
    if request.method == 'POST':
        form = CommentForm(request.POST, instance=comment)
        if form.is_valid():
            form.save()
            return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/comment.html', {
        'comment': comment, 'form': form,
    })


@login_required
def delete_comment(request, post_id, comment_id):
    post = _visible_post(request, post_id)
    comment = get_object_or_404(Comment, pk=comment_id, post=post)
    if comment.author_id != request.user.pk:
        return redirect('blog:post_detail', post_id=post_id)
    if request.method == 'POST':
        comment.delete()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/comment.html', {'comment': comment})
